import subprocess
import sys


def update_pip():
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])


def install(package):
    """使用pip安装包"""
    command = [sys.executable, "-m", "pip", "install"]
    if isinstance(package, list):
        command.extend(package)
    if isinstance(package, str):
        command.append(package)
    subprocess.run(command, check=True)


def install_torch():
    if check_package("torch"):
        print(f"torch 已安装")
        return
    package = [
            "torch",
            "torchvision",
            "torchaudio",
            "--extra-index-url",
            "https://download.pytorch.org/whl/cu129"
        ]
    install(package)


def check_package(package_name):
    """检查 package 是否正常"""
    import importlib.util
    if importlib.util.find_spec(package_name) is not None:
        return True
    return False


def installer():
    packages = [
        "loguru",
        "chardet",
        "hyperlpr3",
        "fastapi",
        "uvicorn",
    ]

    for package in packages:
        if check_package(package):
            print(f"{package} 已安装")
            continue
        install(package)

    # 有一部分库需要指定版本，或者pip和实际import名称不一致的
    packages_version = [
        # ("yaml", "pyyaml"),
        # ("numpy", "numpy==1.26.4")
    ]

    for package in packages_version:
        name = package[0]
        if check_package(name):
            print(f"{name} 已安装")
            continue
        package = package[1]
        install(package)

    # torch 需单独安装，指定版本和CUDA版本，默认直接安装的是cpu最新版本
    # 注意，部分库可能需要torch前置安装，可以把这个移到前面去。
    # install_torch()


if __name__ == '__main__':
    update_pip()
    installer()
