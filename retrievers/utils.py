from importlib.util import find_spec


def check_pkg(package_name: str) -> None:
    if find_spec(package_name) is None:
        raise ImportError(
            f"Optional dependency '{package_name}' is not installed. "
            f"Install it to use this retriever."
        )
