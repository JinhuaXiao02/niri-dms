"""Kitty geninclude: use its own compiler first and leave unsupported builds usable."""
import os
from pathlib import Path
import shlex
import shutil

from kitty import constants


def enable():
    if tuple(constants.version) != (0, 51, 1):
        return
    private = Path.home() / ".local/lib/niriflow/prompt-fx/bin/slangc"
    if not shutil.which("slangc") and not os.environ.get("SLANGC") and os.access(private, os.X_OK):
        os.environ["SLANGC"] = shlex.quote(str(private))
        print("env SLANGC")
    if shutil.which(constants.slangc()[0]):
        pipeline = Path(__file__).resolve().with_name("nf-prompt.pipeline")
        print("custom_shaders", shlex.quote(str(pipeline)))


enable()
