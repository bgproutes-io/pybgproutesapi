from setuptools import setup, find_packages

setup(
    name="pybgproutesapi",
    version="0.1.6",
    description="Python bindings for the bgproutes.io API",
    author="Thomas Holterbach and Thomas Alfroy",
    author_email="contact@bgproutes.io",
    packages=find_packages(),
    install_requires=[
        "requests>=2.25.0",
        "keyring>=25",
        "filelock>=3.13",
        "platformdirs>=3",
    ],
    entry_points={"console_scripts": ["bgproutes=pybgproutesapi.__main__:main"]},
    python_requires=">=3.10",
    classifiers=[
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Operating System :: OS Independent",
    ],
)
