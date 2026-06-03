import sys
import os
from datetime import datetime

os.chdir(os.path.dirname(os.path.abspath(__file__)))


def main():
    args = sys.argv[1:]

    if "--morning" in args:
        from morning import run
        run()
    elif "--evening" in args:
        from evening import run
        run()
    else:
        print("=" * 50)
        print("  TouTiaoAuto - 头条创作助手")
        print(f"  当前时间: {datetime.now().strftime('%H:%M')}")
        print("=" * 50)
        print()
        print("  请选择要执行的操作：")
        print("  1) 早间科技版块")
        print("  2) 傍晚商业版块")
        print("  0) 退出")
        print()
        choice = input("  输入数字: ").strip()

        if choice == "1":
            from morning import run
            run()
        elif choice == "2":
            from evening import run
            run()
        else:
            print("  退出。")


if __name__ == "__main__":
    main()
