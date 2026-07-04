"""
LLM Configuration Agent — Gerencia chaves, provedores e modelos.

O usuario conversa em linguagem natural:
  "Cadastrar minha chave da OpenAI sk-..."
  "Usar modelos gratuitos"
  "Mostrar provedores configurados"
  "Qual modelo e melhor para debugging?"

O Quimera faz o resto: valida, salva, testa, responde.
"""
import os, json, re, urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field


@dataclass
class ProviderStatus:
    name: str
    configured: bool
    tested: bool
    models_available: int = 0
    free_tier: bool = False
    error: str = ""


class LLMConfig:
    """
    Configuration Agent. Single entry point for all LLM setup.

    Usage:
        config = LLMConfig()

        # Cadastrar chave
        config.register_key("openai", "sk-proj-abc123...")

        # Verificar status
        status = config.status()
        for s in status:
            print(f"{s.name}: {'OK' if s.configured else 'NOT SET'}")

        # Selecionar modelo por capacidade
        model = config.best_for("debugging", prefer_free=True)
    """

    def __init__(self, project_root: str = None):
        self.project_root = Path(project_root or os.getcwd())
        self.env_file = self.project_root / ".env"

        # Load models catalog
        catalog_path = Path(__file__).parent / "models.json"
        with open(catalog_path) as f:
            self.catalog = json.load(f)

        self.models = self.catalog["models"]
        self.providers = self.catalog["providers"]
        self.defaults = self.catalog["defaults"]

    # ── API Key Management ──────────────────────────

    def register_key(self, provider: str, api_key: str, save: bool = True) -> Tuple[bool, str]:
        """
        Register an API key for a provider.

        Returns (success, message).
        """
        # Detect provider from key format
        if provider == "auto":
            provider = self._detect_provider_from_key(api_key)

        if provider not in self.providers:
            return False, f"Provider '{provider}' nao encontrado. Disponiveis: {', '.join(self.providers)}"

        provider_info = self.providers[provider]
        env_var = provider_info.get("api_key_env", f"{provider.upper()}_API_KEY")

        # Validate format
        if not self._validate_key_format(provider, api_key):
            return False, f"Formato de chave invalido para {provider}. Exemplo: {self._key_example(provider)}"

        # Test connectivity
        ok, msg = self._test_connection(provider, api_key)
        if not ok:
            return False, f"Falha ao testar conexao: {msg}"

        # Save to .env
        if save:
            self._save_to_env(env_var, api_key)

        # Set in current environment
        os.environ[env_var] = api_key

        return True, f"{provider_info['name']} configurado com sucesso. Variavel: {env_var}"

    def remove_key(self, provider: str) -> Tuple[bool, str]:
        """Remove a provider's API key."""
        if provider not in self.providers:
            return False, f"Provider '{provider}' nao encontrado."

        env_var = self.providers[provider].get("api_key_env", "")
        if env_var in os.environ:
            del os.environ[env_var]

        # Remove from .env
        self._remove_from_env(env_var)

        return True, f"Chave de {self.providers[provider]['name']} removida."

    def list_keys(self) -> List[ProviderStatus]:
        """List all configured providers and their status."""
        results = []
        for pid, pinfo in self.providers.items():
            env_var = pinfo.get("api_key_env", "")
            key = os.getenv(env_var, "")
            configured = bool(key)

            status = ProviderStatus(
                name=pinfo["name"],
                configured=configured,
                tested=False,
            )

            if configured:
                ok, _ = self._test_connection(pid, key)
                status.tested = ok
                # Count models for this provider
                status.models_available = sum(
                    1 for m in self.models.values()
                    if m["provider"] == pid
                )

            results.append(status)

        return results

    # ── Model Selection ─────────────────────────────

    def best_for(self, capability: str, prefer_free: bool = True) -> Optional[Dict]:
        """
        Select the best model for a given capability.

        capability: 'debugging', 'code_generation', 'reasoning', 'planning', etc.
        prefer_free: prioritize free models
        """
        candidates = []

        for model_id, model_info in self.models.items():
            caps = model_info.get("capabilities", {})
            score = caps.get(capability, 0)

            if score == 0:
                continue

            pid = model_info["provider"]
            provider_info = self.providers.get(pid, {})
            env_var = provider_info.get("api_key_env", "")
            api_key = os.getenv(env_var, "")

            if not api_key:
                continue

            is_free = model_info.get("free", False)

            candidates.append({
                "model": model_id,
                "provider": pid,
                "provider_name": provider_info.get("name", pid),
                "score": score,
                "free": is_free,
                "max_context": model_info.get("max_context", 0),
                "speed_ms": caps.get("speed_ms", 0),
            })

        if not candidates:
            return None

        # Sort: free models first if prefer_free, then by score
        candidates.sort(key=lambda x: (
            not (prefer_free and x["free"]),  # free first
            -x["score"],  # highest score first
        ))

        return candidates[0]

    def available_models(self) -> List[Dict]:
        """List all models that have valid API keys configured."""
        available = []
        for model_id, model_info in self.models.items():
            pid = model_info["provider"]
            provider_info = self.providers.get(pid, {})
            env_var = provider_info.get("api_key_env", "")
            if os.getenv(env_var, ""):
                available.append({
                    "model": model_id,
                    "provider": pid,
                    "provider_name": provider_info.get("name", pid),
                    "free": model_info.get("free", False),
                    "capabilities": model_info.get("capabilities", {}),
                    "max_context": model_info.get("max_context", 0),
                })
        return available

    # ── Internal ────────────────────────────────────

    def _detect_provider_from_key(self, api_key: str) -> str:
        """Auto-detect provider from API key format."""
        if api_key.startswith("sk-or-v1") or api_key.startswith("sk-or-"):
            return "openrouter"
        elif api_key.startswith("sk-proj") or api_key.startswith("sk-"):
            return "openai"
        elif api_key.startswith("sk-ant"):
            return "anthropic"
        elif api_key.startswith("gsk_"):
            return "groq"
        elif api_key.startswith("AIza"):
            return "google"
        elif len(api_key) == 32 and not api_key.startswith("sk"):
            return "mistral"
        elif api_key.startswith("fw_"):
            return "fireworks"
        return "openrouter"  # fallback

    def _validate_key_format(self, provider: str, api_key: str) -> bool:
        """Basic format validation."""
        min_lengths = {
            "openrouter": 20,
            "mistral": 20,
            "anthropic": 20,
            "groq": 20,
            "together": 20,
            "google": 30,
            "openai": 20,
        }
        return len(api_key) >= min_lengths.get(provider, 10)

    def _key_example(self, provider: str) -> str:
        examples = {
            "openrouter": "sk-or-v1-abc123...",
            "mistral": "ABC123def456...",
            "anthropic": "sk-ant-api03-abc...",
            "groq": "gsk_abc123...",
            "together": "abc123def456...",
            "google": "AIzaSyABC123...",
        }
        return examples.get(provider, "sua-chave-api")

    def _test_connection(self, provider: str, api_key: str) -> Tuple[bool, str]:
        """Test if the API key works by making a minimal call."""
        provider_info = self.providers.get(provider, {})
        if not provider_info:
            return False, "Provider desconhecido"

        url = provider_info.get("base_url", "")
        if not url:
            return False, "URL nao configurada"

        # Build a minimal test request
        try:
            body = json.dumps({
                "model": self.defaults.get("model", "gpt-oss-120b:free"),
                "messages": [{"role": "user", "content": "say OK"}],
                "max_tokens": 2,
            }).encode()

            headers = {"Content-Type": "application/json"}

            auth_type = provider_info.get("auth_type", "bearer")
            if auth_type == "query_param":
                url = f"{url}?key={api_key}"
            else:
                prefix = provider_info.get("auth_prefix", "Bearer")
                headers[provider_info.get("auth_header", "Authorization")] = f"{prefix} {api_key}"

            # Add extra headers for OpenRouter
            for k, v in provider_info.get("extra_headers", {}).items():
                headers[k] = v

            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
                return True, "Conexao OK"

        except urllib.error.HTTPError as e:
            if e.code == 401 or e.code == 403:
                return False, f"Chave invalida (HTTP {e.code})"
            elif e.code == 429:
                return False, "Rate limit — tente novamente em alguns minutos"
            else:
                body = e.read().decode()[:100]
                return False, f"Erro HTTP {e.code}: {body}"
        except Exception as e:
            return False, str(e)[:100]

    def _save_to_env(self, key: str, value: str):
        """Save key=value to .env file."""
        lines = {}
        if self.env_file.exists():
            for line in self.env_file.read_text().split('\n'):
                if '=' in line:
                    k, v = line.split('=', 1)
                    lines[k.strip()] = v.strip()

        lines[key] = value

        content = '\n'.join(f"{k}={v}" for k, v in lines.items())
        self.env_file.write_text(content + '\n')

    def _remove_from_env(self, key: str):
        """Remove a key from .env file."""
        if not self.env_file.exists():
            return
        lines = {}
        for line in self.env_file.read_text().split('\n'):
            if '=' in line:
                k, v = line.split('=', 1)
                if k.strip() != key:
                    lines[k.strip()] = v.strip()

        content = '\n'.join(f"{k}={v}" for k, v in lines.items())
        self.env_file.write_text(content + '\n')


# ── CLI ────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    config = LLMConfig()

    if len(sys.argv) > 1:
        cmd = sys.argv[1]
    else:
        cmd = "status"

    if cmd == "status":
        print("Provedores configurados:")
        for s in config.list_keys():
            icon = "✅" if s.configured and s.tested else "❌"
            free = "(gratis)" if s.free_tier else ""
            print(f"  {icon} {s.name}: {s.models_available} modelos {free}")

    elif cmd == "register" and len(sys.argv) >= 4:
        provider = sys.argv[2]
        key = sys.argv[3]
        ok, msg = config.register_key(provider, key)
        print(f"{'✅' if ok else '❌'} {msg}")

    elif cmd == "remove" and len(sys.argv) >= 3:
        provider = sys.argv[2]
        ok, msg = config.remove_key(provider)
        print(f"{'✅' if ok else '❌'} {msg}")

    elif cmd == "best" and len(sys.argv) >= 3:
        capability = sys.argv[2]
        prefer_free = "--paid" not in sys.argv
        best = config.best_for(capability, prefer_free=prefer_free)
        if best:
            free_tag = "FREE" if best["free"] else "pago"
            print(f"Melhor para {capability}: {best['model']} ({best['provider_name']}, {free_tag})")
            print(f"  Score: {best['score']}/100, Contexto: {best['max_context']}, Velocidade: ~{best['speed_ms']}ms")
        else:
            print("Nenhum modelo configurado para essa capacidade.")

    elif cmd == "models":
        print("Modelos disponiveis (com chave configurada):")
        for m in config.available_models():
            free = "FREE" if m["free"] else "pago"
            print(f"  {m['model']} ({m['provider_name']}, {free})")

    elif cmd == "test" and len(sys.argv) >= 3:
        provider = sys.argv[2]
        env_var = config.providers.get(provider, {}).get("api_key_env", "")
        key = os.getenv(env_var, "")
        if key:
            ok, msg = config._test_connection(provider, key)
            print(f"{'✅' if ok else '❌'} {msg}")
        else:
            print(f"❌ Nenhuma chave encontrada para {provider}. Use: export {env_var}=sua-chave")

    else:
        print("""
LLM Configuration Agent — Comandos:

  python -m quimera.llm_config status           Mostrar provedores configurados
  python -m quimera.llm_config register PROV KEY Cadastrar chave (auto-detecta provedor)
  python -m quimera.llm_config remove PROV       Remover chave
  python -m quimera.llm_config models            Listar modelos disponiveis
  python -m quimera.llm_config best CAPABILITY   Melhor modelo para uma tarefa
  python -m quimera.llm_config test PROV         Testar conexao

Exemplos:
  python -m quimera.llm_config register auto sk-or-v1-abc123...
  python -m quimera.llm_config best debugging
  python -m quimera.llm_config status
""")
