import re
from collections import Counter
from typing import Any


def normalize_message(message: str) -> str:
    """Normalize finding text for deterministic comparison."""
    message = message.lower().strip()
    message = re.sub(r"`([^`]*)`", r"\1", message)
    message = re.sub(r"[^a-z0-9_./ ]", " ", message)
    return " ".join(message.split())


def finding_key(finding: dict[str, Any]) -> tuple:
    """Create a stable comparison key for a finding."""
    return (
        finding["file_path"].replace("\\", "/").lower(),
        finding.get("line"),
        finding["severity"].lower(),
        normalize_message(finding["message"]),
    )


def compare_findings(
    provider_findings: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """
    Compare findings across providers.

    Exact normalized matches are shared.
    Findings not matched by another provider remain provider-specific.
    Original finding records are preserved.
    """
    if len(provider_findings) < 2:
        raise ValueError("At least two providers are required")

    providers = sorted(provider_findings)

    indexed = {}

    for provider, findings in provider_findings.items():
        provider_index = {}

        for finding in findings:
            key = finding_key(finding)
            provider_index.setdefault(key, []).append(finding)

        indexed[provider] = provider_index

    all_keys = set()

    for provider_index in indexed.values():
        all_keys.update(provider_index)

    shared = []
    unique = {provider: [] for provider in providers}

    for key in sorted(all_keys):
        matches = {provider: indexed[provider].get(key, []) for provider in providers}

        present = [provider for provider, findings in matches.items() if findings]

        if len(present) == len(providers):
            shared.append(
                {
                    "key": list(key),
                    "providers": {
                        provider: matches[provider] for provider in providers
                    },
                }
            )
        else:
            for provider in present:
                unique[provider].extend(matches[provider])

    severity_counts = {}

    for provider in providers:
        severity_counts[provider] = dict(
            Counter(
                finding["severity"].lower() for finding in provider_findings[provider]
            )
        )

    return {
        "providers": providers,
        "shared_findings": shared,
        "unique_findings": unique,
        "summary": {
            "shared_count": len(shared),
            "unique_counts": {
                provider: len(unique[provider]) for provider in providers
            },
            "total_findings": {
                provider: len(provider_findings[provider]) for provider in providers
            },
        },
        "severity_counts": severity_counts,
    }
