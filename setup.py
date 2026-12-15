"""Setuptools build hook to keep ai_fixed/test_*.py out of installed wheels."""

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py


class CleanBuildPy(_build_py):
    def find_package_modules(self, package, package_dir):
        modules = super().find_package_modules(package, package_dir)
        return [
            (pkg, mod, path)
            for pkg, mod, path in modules
            if not mod.startswith("test_")
        ]


setup(cmdclass={"build_py": CleanBuildPy})
