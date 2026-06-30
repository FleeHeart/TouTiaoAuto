import sys
import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))


def main():
    print("=" * 50)
    print("  AutoLayout - 本地内容创作助手")
    print("=" * 50)
    print()
    print("  启动可视化界面中...")
    print("  打开后访问: http://127.0.0.1:8088")
    print()
    print("  可用合集：科技 │ 商业 │ 影评 │ 综艺 │ 心理科普")
    print("  （科技/商业 → 科技商业账号，影评/综艺 → 影评综艺账号）")
    print()
    os.system("start http://127.0.0.1:8088")

    import nicegui_app


if __name__ == "__main__":
    main()
