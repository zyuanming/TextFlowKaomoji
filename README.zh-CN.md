# TextFlow 颜文字离线目录

[English](README.md)

这是一个开放、可复现的颜文字资源构建仓库。它从
[kaomojis.jp](https://kaomojis.jp) 公共 API 获取数据，清洗、分类、去重，
生成适合输入法和本地优先应用使用的紧凑 SQLite 离线目录，并加入中文、全拼和
拼音首字母搜索索引。

仓库公开以下内容：

- 数据获取、清洗和 SQLite 编译脚本；
- 拼音索引和发布包验证脚本；
- 单元测试、格式文档及性能研究；
- GitHub Actions 持续集成和签名发布流程。

生成的数据库不会提交到 Git 历史，而是作为 GitHub Release 资产发布。稳定入口
是 [`catalog/latest.json`](catalog/latest.json)，其中指向不可变的版本资产。

## 本地构建

需要 Python 3.11+、OpenSSL 3，以及访问 kaomojis.jp 的网络环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# macOS 如果 PATH 中优先使用系统 LibreSSL：
export OPENSSL=/opt/homebrew/bin/openssl

python scripts/build_kaomoji_pack.py \
  --output-dir build/2026.08.29 \
  --version 2026.08.29 \
  --database-url https://example.invalid/kaomoji-pack.sqlite3.gz

python scripts/augment_catalog_pinyin.py \
  --database build/2026.08.29/kaomoji-pack.sqlite3
```

不传私钥时会生成仅供本地开发使用的未签名清单。正式版本由 GitHub Actions 使用
仓库加密 Secret 签名，私钥不得进入 Git。

## 发布原则

- 每个版本号只发布一次，发布资产保持不可变；
- 遵守上游 60 次请求/分钟的公平使用限制和缓存要求；
- 发布前必须通过哈希、Ed25519、SQLite 完整性、Schema 和条目数量验证；
- 保留 `Powered by kaomojis.jp` 来源声明；
- 编译器语义变化必须附带最小数据样例和回归测试。

代码采用 MIT License。目录数据来自 kaomojis.jp 公共 API，相关来源和第三方权利
说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
