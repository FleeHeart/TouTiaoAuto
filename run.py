import sys
import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))


def main():
    print("=" * 50)
    print("  TouTiaoAuto - 头条多账号创作助手")
    print("=" * 50)
    print()
    print("  启动可视化界面中...")
    print("  打开后访问: http://127.0.0.1:8088")
    print()
    print("  可用账号：科技商业 / 影评综艺 / 心理科普")
    print()
    os.system("start http://127.0.0.1:8088")

    import nicegui_app


if __name__ == "__main__":
    main()
