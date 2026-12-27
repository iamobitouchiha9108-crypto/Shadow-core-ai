"""Entry point for SHADOW-CORE-AI v3."""

import argparse
from shadow_core.app import main as run_server


def cli():
    parser = argparse.ArgumentParser(description="SHADOW-CORE-AI v3 Personal AI Operating Assistant")
    parser.add_argument("--mode", choices=("local", "cloud", "hybrid", "server"), default=None, help="Operating mode (local, cloud, hybrid, or server)")
    parser.add_argument("--host", default=None, help="Bind host (defaults to 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Bind port (defaults to 8000)")
    args = parser.parse_args()
    run_server(mode=args.mode, host=args.host, port=args.port)


if __name__ == "__main__":
    cli()
