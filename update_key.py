import re, os

env_path = os.path.join(os.path.dirname(__file__), ".env")

if not os.path.exists(env_path):
    print(".env 文件不存在，请先运行 setup.bat")
    input("按回车退出...")
    exit(1)

with open(env_path, "r", encoding="utf-8") as f:
    content = f.read()

current = ""
for line in content.splitlines():
    if line.startswith("API_KEY="):
        current = line.replace("API_KEY=", "")
        break

print("=" * 50)
print("  更新 API Key")
print("=" * 50)
print()
print(f"当前 Key: {current[:20]}..." if len(current) > 20 else f"当前 Key: {current}")
print()

new_key = input("请输入新的 API Key: ").strip()
if not new_key:
    print("输入为空，取消更新。")
    input("按回车退出...")
    exit(0)

content = re.sub(r"^API_KEY=.*", f"API_KEY={new_key}", content, flags=re.M)

with open(env_path, "w", encoding="utf-8") as f:
    f.write(content)

print()
print("API Key 已更新！")
print("你可以随时双击此文件再次更新。")
input("按回车退出...")
