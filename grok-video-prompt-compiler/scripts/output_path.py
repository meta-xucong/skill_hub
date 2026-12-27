"""Prevent a local report from replacing the input, including hard links."""
import os


def check_distinct(source, output):
    if source is None or output is None:
        return
    try:
        same = source.resolve(strict=True) == output.resolve(strict=False)
        if not same:
            try:
                same = os.path.samefile(source, output)
            except FileNotFoundError:
                if output.is_symlink():
                    raise OSError("dangling output link")
    except (OSError, RuntimeError) as exc:
        raise OSError("cannot verify input/output identity") from exc
    if same:
        raise OSError("report must not overwrite the input")
