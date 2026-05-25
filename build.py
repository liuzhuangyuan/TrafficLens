import datetime
import os
import re
import subprocess
import shutil
import sys
import time
from loguru import logger


def generate_build_info():
    version_file = "version.py"
    tmp_version_file = "_version.py"
    """生成构建信息文件"""
    build_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 读取原始版本文件
    with open(version_file, "r") as f:
        content = f.read()

    # 替换时间
    content = re.sub(r'BUILD_TIME\s*=\s*".*?"', f'BUILD_TIME = "{build_time}"', content)

    # 写入临时文件
    with open(tmp_version_file, "w") as f:
        f.write(content)
    
    # 等待1s，等待文件句柄完全关闭
    time.sleep(1)   # 偶尔会出现 _version.py 被占用，所以需要等待

    # 原子替换操作
    os.replace(tmp_version_file, version_file)


def install(package):
    """使用pip安装包"""
    subprocess.check_call([sys.executable, "-m", "pip", "install", package])


def check_pyinstaller():
    """检查 pyinstaller 是否正常"""
    import importlib.util
    if importlib.util.find_spec("PyInstaller") is not None:
        pass
    else:
        install("PyInstaller")


def package(app_name, main_script, model="D"):
    """执行打包操作"""
    check_pyinstaller()

    if "f" in model or "F" in model:
        model = "F"
    else:
        model = "D"

    cmd = ["pyinstaller",
           f"--name={app_name}",
           f"-{model}",   # -F 单文件模式, -D 多文件模式
           main_script
    ]

    def remove_dir(dir_path):
        dir_path = os.path.abspath(dir_path)
        if os.path.exists(dir_path):
            shutil.rmtree(dir_path)
            logger.warning(f"remove dir: {dir_path}")

    def remove_file(file_path):
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.warning(f"remove file: {file_path}")

    # 清理历史构建
    remove_dir(f"dist/{app_name}")
    remove_dir(f"build/{app_name}")
    # .spec 文件删除
    remove_file(f"{app_name}.spec")

    # 执行打包命令
    subprocess.run(cmd,  check=True)

    if model == "F":
        return f"dist/{app_name}.exe"
    return f"dist/{app_name}/{app_name}.exe"
    

def copy_dir(src_dir, dst_dir):
    if not os.path.exists(src_dir):
        raise FileNotFoundError(f"源文件夹 '{src_dir}' 不存在")

    if os.path.exists(dst_dir):
        shutil.rmtree(dst_dir)

    shutil.copytree(src_dir, dst_dir)
    logger.info(f"成功拷贝 '{src_dir}' 到 '{dst_dir}'")
    
    
def copy_file(src_file, dst_file):
    if not os.path.exists(src_file):
        raise FileNotFoundError(f"源文件 '{src_file}' 不存在")

    if os.path.exists(dst_file):
        os.remove(dst_file)

    dst_dir = os.path.dirname(dst_file)
    os.makedirs(dst_dir, exist_ok=True)

    shutil.copy(src_file, dst_file)
    logger.info(f"成功拷贝 '{src_file}' 到 '{dst_file}'")


def build_example():
    """
    打包示例，可以自己写一个函数，因为一个项目可能不止一个文件打包，可能有client和server
    """
    APP_NAME = "Server"     # 最终输出的app名称
    SCRIPT_FILE = "server.py"  # 打包的脚本名称(相对路径或绝对路径)

    # 1. 更新构建信息，主要是更新构建时间，用于将构建时间打包到最终目标exe内
    generate_build_info()
    # 2. 开始打包, 第三个参数打包模式，默认D输出文件夹，可以改为F输出单个文件(如果需要)
    file = package(APP_NAME, SCRIPT_FILE, "D")
    print(f"✅ 构建完成，输出文件：{file}")
    # 3. 后续如果有文件需要拷贝的可以在后续操作，比如拷贝没有打包进去的依赖库，模型文件等。
    import sysconfig
    site_packages = sysconfig.get_paths()["purelib"]  # "venv/Lib/site-packages"
    package_lib = f"dist/{APP_NAME}/_internal"
    package_dir = f"dist/{APP_NAME}"
    # 拷贝模型等内容
    copy_dir(".cache", os.path.join(package_dir, ".cache"))
    # 拷贝没有正常打包的环境
    copy_dir(os.path.join(site_packages, "torch"), os.path.join(package_lib, "torch"))


if __name__ == '__main__':
    build_example()
