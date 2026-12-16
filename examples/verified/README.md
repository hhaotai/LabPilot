# SWE-bench Verified · 两次公开提交

两份 CSV 从 [SWE-bench 网站的 leaderboard 数据](https://github.com/SWE-bench/swe-bench.github.io/blob/193160a463a435d05cf44a1fa9dc5eac832113c3/data/leaderboards.json) 整理而来。数据提供方为 [SWE-bench](https://www.swebench.com/) 及相应提交者。保留实例编号，按仓库分组，将 resolved 映射为 0 或 1，按编号排序。未复制问题文本、模型输出、轨迹或解题代码。

- A 为 20260217_mini-v2.0.0_gpt-5-2-high
- B 为 20260217_mini-v2.0.0_claude-4-5-sonnet-high

两条记录均标记 mini-SWE-agent 2.0.0、一次尝试。它们是为了展示口径敏感性而事后挑选的公开记录。未独立核验执行环境，也不能据此断言模型总体优劣。仓库等权是演示中的另一个研究问题，并非官方榜单成绩。假设和备选解释由演示作者提出。

CSV 数据沿用[上游许可](https://github.com/SWE-bench/swe-bench.github.io/blob/193160a463a435d05cf44a1fa9dc5eac832113c3/LICENSE) [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)，仅供非商业用途。详见 [LICENSE.txt](LICENSE.txt)。软件代码另按 [MIT](../../LICENSE) 提供。数据未打包进 Python wheel。上游未参与或认可本项目。

在仓库根目录运行 `python scripts/verify_verified.py` 可下载固定版本的官方 JSON 并逐行核对。可以传入本地文件路径离线核对。验证脚本不改变现有数据。
