from setuptools import setup, find_packages

setup(
    name="uwe_news",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "requests",
        "pyyaml",
        "pandas",
    ],
    python_requires=">=3.8",
)
