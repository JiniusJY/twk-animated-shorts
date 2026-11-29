#!/usr/bin/env python3
"""
Audition the episode hook across Fish Audio deliveries before committing to a full render.

Generates short (~10s) reads of the hook (first ~2 sentences of the script) in
several directions (default: curious / skeptical / payoff) using the S2 cue
syntax, so a human can pick the best delivery. Requires FISH_API_KEY +
FISH_VOICE_ID; use --dry-run to print the request payloads without calling.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import voice  # noqa: E402

DIRECTIONS = {
    "curious": "Genuinely curious, leaning in, light and quick.",
    "skeptical": "Skeptical, deadpan, slightly amused disbelief.",
    "payoff": "Confident storyteller delivering the punchline, warm smirk.",
}


def hook_text(script: str, seconds: float = 10.0, wps: float = 3.7) -> str:
    words = script.split()
    take = max(8, int(seconds * wps))
    return " ".join(words[:take])


def main():
    ap = argparse.ArgumentParser(description="Audition Deepgram Aura-2 or Fish Audio hook deliveries")
    ap.add_argument("--episode", required=True, help="Path to episode dir or episode.json")
    ap.add_argument("--provider", choices=("auto", "deepgram", "fish"), default="auto")
    ap.add_argument("--voices", default="aura-2-apollo-en,aura-2-orion-en,aura-2-draco-en,aura-2-thalia-en")
    ap.add_argument("--directions", default="curious,skeptical,payoff")
    ap.add_argument("--out", default="out/auditions")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--dry-run", action="store_true", help="Print payloads, no API calls")
    args = ap.parse_args()

    ep_path = Path(args.episode)
    if ep_path.is_dir():
        ep_path = ep_path / "episode.json"
    ep = json.loads(ep_path.read_text(encoding="utf-8"))
    text = hook_text(ep["script"], args.seconds)
    voice_cfg = ep.get("voice", {})

    deepgram_key = os.environ.get("DEEPGRAM_API_KEY", "").strip()
    provider = args.provider
    if provider == "auto":
        provider = "deepgram" if deepgram_key else "fish"

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    failures = 0

    if provider == "deepgram":
        for model_name in [v.strip() for v in args.voices.split(",") if v.strip()]:
            clean = voice.strip_cues(text)
            payload = {"model": model_name, "encoding": "mp3", "text": clean}
            if args.dry_run:
                print(f"--- {model_name} ---")
                print(json.dumps(payload, indent=2))
                manifest.append({"voice": model_name, "provider": "deepgram", "payload": payload})
                continue
            dest = out_dir / f"{ep_path.parent.name}-hook-{model_name}.mp3"
            try:
                used_provider, used_model = voice.synth_deepgram(text, dest, deepgram_key, model_name)
            except Exception as exc:
                print(f"[{model_name}] failed: {exc}", file=sys.stderr)
                failures += 1
                continue
            if not dest.is_file() or dest.stat().st_size == 0:
                failures += 1
                continue
            manifest.append({"voice": model_name, "file": str(dest), "provider": used_provider, "model": used_model})
            print(f"[{model_name}] -> {dest}")
    else:
        for name in [d.strip() for d in args.directions.split(",") if d.strip()]:
            direction = DIRECTIONS.get(name, name)
            cued = voice.direct_script(text, {"direction": direction})
            payload = {
                "model": voice.MODEL_ORDER[0],
                "direction": direction,
                "temperature": voice_cfg.get("temperature", 0.85),
                "top_p": voice_cfg.get("topP", 0.8),
                "text": cued,
            }
            if args.dry_run:
                print(f"--- {name} ---")
                print(json.dumps(payload, indent=2))
                manifest.append({"direction": name, "payload": payload})
                continue
            dest = out_dir / f"{ep_path.parent.name}-hook-{name}.mp3"
            try:
                used_provider, used_model = voice.synth_fish_audio(text, dest, os.environ["FISH_API_KEY"], os.environ["FISH_VOICE_ID"], {**voice_cfg, "beats": [], "direction": direction})
            except Exception as exc:
                print(f"[{name}] failed: {exc}", file=sys.stderr)
                failures += 1
                continue
            if not dest.is_file() or dest.stat().st_size == 0:
                failures += 1
                continue
            manifest.append({"direction": name, "file": str(dest), "provider": used_provider, "model": used_model})
            print(f"[{name}] -> {dest}")

    (out_dir / "audition_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if failures:
        raise SystemExit(f"{failures} audition(s) failed; do not treat partial output as an approved take")
    print("Listen, pick a direction, then set voice.direction in episode.json.")


if __name__ == "__main__":
    main()
