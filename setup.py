from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="Topsis-Anvvi-102317133",           # PyPI name — hyphens are fine here
    version="1.0.0",
    author="Anvvi",
    author_email="anvvimalik@example.com",   # ← your real email
    description="TOPSIS multi-criteria decision making — CLI tool with sensitivity dashboard",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://pypi.org/project/Topsis-Anvvi-102317133/",
    packages=find_packages(),
    package_data={
        "Topsis_Anvvi_102317133": ["sensitivity_template.html"],
        #  ↑ must EXACTLY match the folder name (underscores)
    },
    install_requires=[
        "pandas>=1.3.0",
        "numpy>=1.21.0",
        "openpyxl>=3.0.0",
    ],
    entry_points={
        "console_scripts": [
            "topsis=Topsis_Anvvi_102317133.Topsiss:main",
            #  ↑ folder_name.module_name:function
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Topic :: Scientific/Engineering :: Mathematics",
        "Topic :: Utilities",
    ],
    python_requires=">=3.7",
)
