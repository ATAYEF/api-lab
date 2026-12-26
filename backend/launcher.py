"""Starts API Lab. PyInstaller builds this file; running it from source works the same way."""

from backend.main import _finish, main

if __name__ == "__main__":
    _finish(main())
