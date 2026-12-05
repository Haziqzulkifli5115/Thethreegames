"""Start one service of the Player build with its own package folder.

    python run_service.py <packages folder> -m uvicorn main:app --port 8301 ...
    python run_service.py <packages folder> web_server.py --pages ...

The folder is added with site.addsitedir, not PYTHONPATH, so its .pth files run. Some packages
need that: pywin32 (used by CrewAI on Windows) puts its modules and DLLs in place this way.
"""
import runpy
import site
import sys


def main():
    packages, rest = sys.argv[1], sys.argv[2:]
    if packages != "-":
        site.addsitedir(packages)
    if rest[:1] == ["-m"]:
        sys.argv = [rest[1]] + rest[2:]
        runpy.run_module(rest[1], run_name="__main__", alter_sys=True)
    else:
        sys.argv = rest
        runpy.run_path(rest[0], run_name="__main__")


if __name__ == "__main__":
    main()
