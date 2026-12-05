#!/usr/bin/env python3
"""Kubernetes manifest conventions linter.

Enforces repository-wide invariants documented in AGENTS.md and docs/:
1. Every container `image:` and Helm `image.repository` must include an explicit
   registry host (workers reject unqualified short image names).
2. Cloudflare IPv4 CIDR lists in Traefik (`k8s/argocd-apps/infra.yaml`) and every
   host CrowdSec middleware (`k8s/edge/hosts/*/middleware.yaml`) must stay in sync.
3. CrowdSec LAPI env must not contain unexpanded `${...}` placeholder values.
"""
from pathlib import Path
import re
import sys

import yaml

INFRA_PATH = Path("k8s/argocd-apps/infra.yaml")
HOST_MIDDLEWARES = sorted(Path("k8s/edge/hosts").glob("*/middleware.yaml"))
PLACEHOLDER_RE = re.compile(r"\$\{[A-Z0-9_]+\}")


def has_registry_host(ref: str) -> bool:
    if "/" not in ref:
        return False
    first = ref.split("/", 1)[0]
    return "." in first or ":" in first or first == "localhost"


def walk_images(node, location: str, errors: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "image":
                if isinstance(value, str) and value.strip():
                    if not has_registry_host(value.strip()):
                        errors.append(f"{location}: image '{value}' is missing a registry host")
                elif isinstance(value, dict):
                    repo = value.get("repository")
                    if isinstance(repo, str) and repo.strip():
                        if not has_registry_host(repo.strip()):
                            errors.append(
                                f"{location}: image.repository '{repo}' is missing a registry host"
                            )
                    # Nested images like image.kubectl.repository
                    for sub_k, sub_v in value.items():
                        if isinstance(sub_v, dict) and isinstance(sub_v.get("repository"), str):
                            sub_repo = sub_v["repository"].strip()
                            if sub_repo and not has_registry_host(sub_repo):
                                errors.append(
                                    f"{location}: image.{sub_k}.repository '{sub_repo}' is missing a registry host"
                                )
            elif key == "runtimeBaseImages" and isinstance(value, dict):
                for rt, img in value.items():
                    if isinstance(img, str) and img.strip() and not has_registry_host(img.strip()):
                        errors.append(
                            f"{location}: runtimeBaseImages.{rt} '{img}' is missing a registry host"
                        )
            elif key == "initContainerImage" and isinstance(value, dict):
                for name, spec in value.items():
                    if isinstance(spec, dict) and isinstance(spec.get("repository"), str):
                        repo = spec["repository"].strip()
                        if repo and not has_registry_host(repo):
                            errors.append(
                                f"{location}: initContainerImage.{name}.repository '{repo}' is missing a registry host"
                            )
            else:
                walk_images(value, location, errors)
    elif isinstance(node, list):
        for item in node:
            walk_images(item, location, errors)


def iter_helm_values(doc: dict):
    spec = doc.get("spec") or {}
    sources = []
    if isinstance(spec.get("source"), dict):
        sources.append(spec["source"])
    if isinstance(spec.get("sources"), list):
        sources.extend(s for s in spec["sources"] if isinstance(s, dict))
    for source in sources:
        helm = source.get("helm") or {}
        values_str = helm.get("values")
        if isinstance(values_str, str) and values_str.strip():
            yield yaml.safe_load(values_str) or {}


def check_images(errors: list[str]) -> None:
    for path in sorted(Path("k8s").rglob("*.yaml")):
        with path.open(encoding="utf-8") as f:
            docs = list(yaml.safe_load_all(f))
        for idx, doc in enumerate(docs):
            if not isinstance(doc, (dict, list)):
                continue
            loc = f"{path}" if len(docs) == 1 else f"{path}#doc{idx}"
            walk_images(doc, loc, errors)
            if isinstance(doc, dict) and doc.get("kind") == "Application":
                app_name = (doc.get("metadata") or {}).get("name", f"doc{idx}")
                for values in iter_helm_values(doc):
                    walk_images(values, f"{path} ({app_name} helm values)", errors)


def check_cloudflare_ips_and_crowdsec(errors: list[str]) -> None:
    with INFRA_PATH.open(encoding="utf-8") as f:
        docs = [d for d in yaml.safe_load_all(f) if isinstance(d, dict)]

    traefik_ips = None
    for doc in docs:
        name = (doc.get("metadata") or {}).get("name")
        if name == "infra-traefik":
            for values in iter_helm_values(doc):
                ports = values.get("ports") or {}
                web_ips = ((ports.get("web") or {}).get("forwardedHeaders") or {}).get("trustedIPs")
                websecure_ips = (
                    (ports.get("websecure") or {}).get("forwardedHeaders") or {}
                ).get("trustedIPs")
                if not web_ips:
                    errors.append(f"{INFRA_PATH}: infra-traefik web trustedIPs is empty")
                elif web_ips != websecure_ips:
                    errors.append(
                        f"{INFRA_PATH}: infra-traefik web and websecure trustedIPs differ"
                    )
                traefik_ips = web_ips
        elif name == "infra-crowdsec":
            for values in iter_helm_values(doc):
                lapi_env = (values.get("lapi") or {}).get("env") or []
                for entry in lapi_env:
                    if not isinstance(entry, dict):
                        continue
                    val = entry.get("value")
                    if isinstance(val, str) and PLACEHOLDER_RE.search(val):
                        errors.append(
                            f"{INFRA_PATH}: infra-crowdsec lapi.env {entry.get('name')} contains unexpanded placeholder '{val}'"
                        )

    if traefik_ips is None:
        errors.append(f"{INFRA_PATH}: infra-traefik Application not found")
        return

    if not HOST_MIDDLEWARES:
        errors.append("No host middleware files found under k8s/edge/hosts/*/middleware.yaml")
        return

    for mw_path in HOST_MIDDLEWARES:
        with mw_path.open(encoding="utf-8") as f:
            mw = yaml.safe_load(f) or {}
        bouncer = ((mw.get("spec") or {}).get("plugin") or {}).get("bouncer") or {}
        mw_ips = bouncer.get("forwardedHeadersTrustedIps")
        if mw_ips != traefik_ips:
            errors.append(
                f"{mw_path}: forwardedHeadersTrustedIps does not match infra-traefik cloudflareIps"
            )


def main() -> int:
    errors: list[str] = []
    check_images(errors)
    check_cloudflare_ips_and_crowdsec(errors)

    if errors:
        print("[FAIL] Kubernetes manifest conventions")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("[OK] All image references have registry hosts, Cloudflare IPs match, and CrowdSec env has no placeholders")
    return 0


if __name__ == "__main__":
    sys.exit(main())
