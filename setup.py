import codecs
import os
import re

from setuptools import setup


def get_version(filename: str) -> str:
    """Extract version string from a Python source file."""
    here = os.path.dirname(os.path.abspath(__file__))
    filepath = os.path.join(here, filename)
    with codecs.open(filepath, encoding="utf-8") as f:
        version_file = f.read()
    version_match = re.search(
        r"^__version__ = ['\"]([^'\"]*)['\"]", version_file, re.M
    )
    if version_match:
        return version_match.group(1)
    raise RuntimeError(f"Unable to find version string in {filename}.")


setup(
    name="pytest-sugar",
    description=(
        "pytest-sugar is a plugin for pytest that changes the default"
        " look and feel of pytest (e.g. progressbar, show tests that"
        " fail instantly)."
    ),
    long_description=open("README.md", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    version=get_version("pytest_sugar.py"),
    url="https://github.com/Teemu/pytest-sugar",
    project_urls={
        "Issue Tracker": "https://github.com/Teemu/pytest-sugar/issues",
    },
    license="BSD",
    author="Teemu, Janne Vanhala and others",
    author_email="orkkiolento@gmail.com, janne.vanhala@gmail.com",
    py_modules=["pytest_sugar"],
    entry_points={"pytest11": ["sugar = pytest_sugar"]},
    zip_safe=False,
    include_package_data=True,
    platforms="any",
    install_requires=["pytest>=7", "termcolor>=2.1.0"],
    extras_require={
        "dev": [
            "black",
            "flake8",
            "pre-commit",
        ]
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "Operating System :: POSIX",
        "Operating System :: Microsoft :: Windows",
        "Operating System :: MacOS :: MacOS X",
        "Topic :: Software Development :: Testing",
        "Topic :: Software Development :: Libraries",
        "Topic :: Utilities",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: Implementation :: PyPy",
    ],
)
