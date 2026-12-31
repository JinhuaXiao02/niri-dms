"""Build Kitty's Wayland module using its own pinned protocol and source lists."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path.cwd()))
import setup as kitty_build

stock, target = map(Path, sys.argv[1:])
target.mkdir(mode=0o700)
shared = target / 'glfw-wayland.so'
kitty_build.env.cc = ['cc']
env = kitty_build.glfw_init_env(kitty_build.env, kitty_build.pkg_config, kitty_build.pkg_version,
                                kitty_build.at_least_version, kitty_build.test_compile, 'wayland')
kitty_build.build_wayland_protocols(env, kitty_build.parallel_run, kitty_build.emphasis,
                                    kitty_build.newer, 'glfw')
subprocess.run(['cc', '-std=gnu11', '-DNDEBUG', '-O2', '-fvisibility=hidden',
                '-fstack-protector-strong', '-D_FORTIFY_SOURCE=3', '-Wl,-z,relro,-z,now',
                '-shared', '-o', shared, *env.cppflags, *env.cflags,
                *['glfw/' + src for src in env.sources], *env.ldpaths], check=True)
module = Path(__file__).parent
shutil.copyfile('LICENSE', target / 'LICENSE')
shutil.copyfile(module / 'titlebar.patch', target / 'titlebar.patch')
hook = (module / 'titlebar.py.in').read_text()
for key, path in (('@STOCK@', stock), ('@LOCAL@', shared)):
    hook = hook.replace(key, hashlib.sha256(path.read_bytes()).hexdigest())
(target / 'titlebar.py').write_text(hook)
