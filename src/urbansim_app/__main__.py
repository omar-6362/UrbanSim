"""Allow launching the desktop shell with ``python -m urbansim_app``."""

from urbansim_app.app import main


if __name__ == "__main__":
    raise SystemExit(main())
