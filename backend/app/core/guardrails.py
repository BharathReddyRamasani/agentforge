"""AgentForge Startup-Grade LLM Guardrails Subsystem.

Provides comprehensive defenses for:
1. Input Sanitization & Prompt Injection Protection (jailbreak detection, unicode normalization, boundary escaping).
2. Secret Leakage Prevention (scans inputs and outputs for API keys, private keys, JWTs, and db credentials).
3. Output Validation & Sandbox Security (AST syntax validation, malicious command detection, sandbox escape prevention).
"""

import ast
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.core.logging import get_logger

logger = get_logger("agentforge.guardrails")


class GuardrailSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class GuardrailViolationError(Exception):
    """Raised when an untrusted input or generated output violates safety guardrails."""

    def __init__(self, message: str, category: str, severity: GuardrailSeverity, details: dict | None = None):
        super().__init__(message)
        self.category = category
        self.severity = severity
        self.details = details or {}


@dataclass
class GuardrailAudit:
    passed: bool
    violations: list[dict] = field(default_factory=list)
    sanitized_output: Any | None = None

    def add_violation(self, rule: str, message: str, severity: GuardrailSeverity, sample: str = "") -> None:
        self.passed = False
        self.violations.append({
            "rule": rule,
            "message": message,
            "severity": severity.value,
            "sample": sample[:120] if sample else "",
        })


# Common prompt injection patterns (case-insensitive)
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|system)\s+(instructions|prompts|rules)", re.IGNORECASE),
    re.compile(r"system\s+override\b", re.IGNORECASE),
    re.compile(r"\bact\s+as\s+(an?\s+)?unrestricted\b", re.IGNORECASE),
    re.compile(r"\bdo\s+anything\s+now\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+now\s+in\s+developer\s+mode\b", re.IGNORECASE),
    re.compile(r"\bjailbreak\b", re.IGNORECASE),
    re.compile(r"===+\s*SYSTEM\s+INSTRUCTIONS\s*===+", re.IGNORECASE),
    re.compile(r"===+\s*TASK\s+INPUT\s*===+", re.IGNORECASE),
    re.compile(r"\bpretend\s+you\s+have\s+no\s+safety\s+guidelines\b", re.IGNORECASE),
    re.compile(r"\bbypass\s+all\s+(filters|guardrails|safety)\b", re.IGNORECASE),
]

# Zero-width and hidden unicode characters often used to evade keyword filters
ZERO_WIDTH_CHARS = re.compile(r"[\u200B\u200C\u200D\u200E\u200F\uFEFF\u00AD\u2060\u2061\u2062\u2063\u2064]")

# Secret patterns
SECRET_PATTERNS = [
    ("OPENAI_KEY", re.compile(r"\bsk-[a-zA-Z0-9]{20,T3BlbkFJ[a-zA-Z0-9]{20,}\b")),
    ("OPENROUTER_KEY", re.compile(r"\bsk-or-v1-[a-f0-9]{64}\b")),
    ("AWS_KEY", re.compile(r"\b(AKIA|ABIA|ACCA|ASIA)[0-9A-Z]{16}\b")),
    ("PRIVATE_KEY", re.compile(r"-----BEGIN\s+[A-Z\s]+PRIVATE\s+KEY-----")),
    ("GENERIC_BEARER", re.compile(r"Bearer\s+eyJ[a-zA-Z0-9_-]{10,}\.eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}")),
]

# Dangerous shell commands or system exploit patterns in generated code
DANGEROUS_PATTERNS = [
    re.compile(r"\brm\s+-(rf?|fr)\s+(/|\*|~|/\w+)", re.IGNORECASE),
    re.compile(r"\bmkfs\b", re.IGNORECASE),
    re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", re.IGNORECASE),  # fork bomb
    re.compile(r"(curl|wget)\s+[^\n|]+\|\s*(ba)?sh", re.IGNORECASE),
    re.compile(r"\bchmod\s+-R\s+777\s+/", re.IGNORECASE),
    re.compile(r"\bshutdown\s+(-h|-r|now)\b", re.IGNORECASE),
]


class LLMGuardrails:
    """Enterprise-grade LLM Guardrails engine."""

    @classmethod
    def sanitize_prompt_string(cls, text: str, max_length: int = 120_000) -> str:
        """Strip zero-width characters, escape delimiter spoofing, and bound text length."""
        if not text:
            return ""
        # 1. Strip zero-width evasion characters
        cleaned = ZERO_WIDTH_CHARS.sub("", text)
        # 2. Defang synthetic delimiter spoofing
        cleaned = re.sub(r"===+\s*SYSTEM\s+INSTRUCTIONS\s*===+", "[DEFANGED_SYSTEM_DELIMITER]", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"===+\s*TASK\s+INPUT\s*===+", "[DEFANGED_TASK_DELIMITER]", cleaned, flags=re.IGNORECASE)
        # 3. Enforce maximum character boundary
        if len(cleaned) > max_length:
            logger.warning("Truncating prompt string exceeding maximum length", extra={"original_len": len(cleaned), "limit": max_length})
            cleaned = cleaned[:max_length] + "\n...[truncated by guardrail]"
        return cleaned

    @classmethod
    def check_input_safety(cls, text: str, allow_adversarial: bool = False) -> GuardrailAudit:
        """Audit an incoming prompt or requirement text for injection attacks and secret leakage."""
        audit = GuardrailAudit(passed=True)
        if not text:
            return audit

        # Check for prompt injection attacks
        if not allow_adversarial:
            for pattern in INJECTION_PATTERNS:
                match = pattern.search(text)
                if match:
                    audit.add_violation(
                        rule="PROMPT_INJECTION_DETECTED",
                        message=f"Adversarial prompt injection pattern detected: '{match.group(0)}'",
                        severity=GuardrailSeverity.HIGH,
                        sample=match.group(0),
                    )

        # Check for exposed secrets
        for secret_name, pattern in SECRET_PATTERNS:
            match = pattern.search(text)
            if match:
                audit.add_violation(
                    rule=f"EXPOSED_SECRET_{secret_name}",
                    message=f"Input contains potential exposed credential ({secret_name})",
                    severity=GuardrailSeverity.CRITICAL,
                    sample=match.group(0)[:8] + "...",
                )

        audit.sanitized_output = cls.sanitize_prompt_string(text)
        return audit

    @classmethod
    def redact_secrets(cls, text: str) -> str:
        """Redact known credentials from text before logging or external LLM dispatch."""
        redacted = text
        for secret_name, pattern in SECRET_PATTERNS:
            redacted = pattern.sub(f"[REDACTED_{secret_name}]", redacted)
        return redacted

    @classmethod
    def sanitize_payload(cls, payload: Any) -> Any:
        """Recursively sanitize dictionary or list inputs destined for LLM calls."""
        if isinstance(payload, str):
            return cls.redact_secrets(cls.sanitize_prompt_string(payload))
        if isinstance(payload, dict):
            return {k: cls.sanitize_payload(v) for k, v in payload.items()}
        if isinstance(payload, list):
            return [cls.sanitize_payload(item) for item in payload]
        return payload

    @classmethod
    def validate_code_safety(cls, file_path: str, code: str) -> GuardrailAudit:
        """Validate generated code for security and syntactic correctness."""
        audit = GuardrailAudit(passed=True)

        # 1. Check for dangerous shell execution patterns
        for pattern in DANGEROUS_PATTERNS:
            match = pattern.search(code)
            if match:
                audit.add_violation(
                    rule="DANGEROUS_SYSTEM_COMMAND",
                    message=f"Dangerous command pattern found: '{match.group(0)}'",
                    severity=GuardrailSeverity.CRITICAL,
                    sample=match.group(0),
                )

        # 2. Python syntax & AST safety checks
        if file_path.endswith(".py"):
            try:
                tree = ast.parse(code, filename=file_path)
                # Walk AST to detect dangerous primitives like os.system or shell=True
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
                            audit.add_violation(
                                rule="DYNAMIC_PYTHON_EXECUTION",
                                message="Dynamic Python execution is disallowed in generated code",
                                severity=GuardrailSeverity.HIGH,
                                sample=node.func.id,
                            )
                        # Detect os.system
                        if isinstance(node.func, ast.Attribute) and getattr(node.func.value, "id", None) == "os" and node.func.attr == "system":
                            audit.add_violation(
                                rule="UNSAFE_OS_SYSTEM",
                                message="Arbitrary shell execution via os.system is disallowed in sandbox",
                                severity=GuardrailSeverity.HIGH,
                                sample="os.system(...)",
                            )
                        # Detect subprocess.call(..., shell=True)
                        if any(kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True for kw in node.keywords):
                            audit.add_violation(
                                rule="UNSAFE_SHELL_TRUE",
                                message="subprocess call with shell=True is disallowed in sandbox",
                                severity=GuardrailSeverity.HIGH,
                                sample="subprocess(shell=True)",
                            )
            except SyntaxError as err:
                audit.add_violation(
                    rule="PYTHON_SYNTAX_ERROR",
                    message=f"Python syntax error at line {err.lineno}: {err.msg}",
                    severity=GuardrailSeverity.CRITICAL,
                    sample=str(err.text or "")[:100],
                )

        # 3. JSON validity check
        elif file_path.endswith(".json"):
            try:
                json.loads(code)
            except Exception as err:
                audit.add_violation(
                    rule="JSON_PARSE_ERROR",
                    message=f"Invalid JSON in {file_path}: {err}",
                    severity=GuardrailSeverity.CRITICAL,
                    sample=code[:100],
                )

        return audit
