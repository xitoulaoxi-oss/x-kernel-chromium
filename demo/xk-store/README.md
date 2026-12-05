# x-kernel ARM64 应用商店

商店支持官网 ARM64 附件直装与已审核软件包安装。安装器验证来源、版本、架构和 SHA-256，并将程序解包到桌面用户目录。已进行查毒和 KVM 试运行的版本额外显示审核记录。

## 启动商店

在 ARM64 x-kernel 桌面以普通用户运行。目录公钥由管理员另行交付和固定。

```bash
python3 -B desktop.py --bundle /path/to/bundle --trusted-key /path/to/trusted.pem
```

图形入口使用 Niri 镜像已有的 GTK 3。也可以运行 `store.py serve`，用客机内的浏览器打开它打印的回环地址。应用安装在 `~/.local/share/xk-store/apps/<应用 ID>/<版本>/`。GTK 界面可搜索应用或发布者，安装完成后提供「启动」。

点击顶部「已安装」，选择应用版本并确认卸载。网页界面的「已安装的应用」也可卸载。卸载只删除选中的程序目录，保留目录外的个人数据、下载缓存和其他版本。可先退出正在运行的应用。目录中的审核记录到期后，已装版本仍可卸载。

```bash
python3 -B store.py uninstall --app wechat --version 4.1.13.29
```

### 离线官网目录

`official-curated.json` 收录 50 款桌面月榜应用及 4 款此前登记的应用，共 54 款。月榜取自 2026-11-28 的[天极下载](https://mydown.yesky.com/rank-month/)，目录保留原始名次、合并项和跳过原因。搜索命中时，带「官网」标记的发布者卡片排在公开目录和镜像结果之前。目录由独立的 Ed25519 公钥验证，包含别名、固定官网域名和路径、审核日期与过期日期。

微信、蓝信、飞书、WPS 365 和钉钉支持「一键安装（官网）」。QQ 3.2.35-54395 支持「一键安装（麒麟合作源）」，使用经银河麒麟 V10 SP1 签名 APT 索引核对的 ARM64 安装包。QQ 卡片保留腾讯官网链接，GTK 中点击「启动」会使用原生 Wayland。固定附件清单 `official-packages.json` 登记包哈希、版本和入口，随代码固定清单摘要。下载与重定向须命中对应规则，宿主缓存和客机安装器均核验 SHA-256，解包时核对包名、版本、ARM64 架构及可执行入口。

WPS 365 ARM64 12.1.2.29183.AK.preread.sw 的解包体积约 3.2 GiB。在麒麟演示启动器的 Niri 页把客机内存设为 `6G` 后，可从官网卡片一键安装。相同候选在 `4G` 下解包曾返回内存不足。

修改目录后使用签名端的私钥重新签署原始文件。公钥摘要固定在 `official.py` 中。

```bash
openssl pkeyutl -sign -rawin -inkey /secure/path/official-curated.pem \
  -in official-curated.json -out official-curated.sig
```

「官网」打开厂商目录登记的页面。Niri 演示客机在宿主机确认后用宿主浏览器打开。缺少浏览器或连接失败时，卡片提供复制链接。联网方式启动的独立商店客机会尝试在客机 Chromium 打开地址。安装按钮在商店内完成传输、校验和安装。

## 公开发布者目录

点击「查公开目录」可同时查询 GitHub 和 Gitee 的公开仓库。结果显示站点、仓库和 Release 页面。Niri 演示客机由宿主代查，打开 Release 时由宿主确认。第三方仓库结果提供浏览入口，审核完成的附件才会进入一键安装目录。

输入应用名、发布者或应用 ID，点击「查公开目录」即可在 GTK 或网页界面内查看公开记录。点击按钮时才会把当前关键词发给 Flathub、GitHub 和 Gitee。麒麟 APT 查询读取本地缓存，关键词留在本机。

[Flathub Verified Apps](https://flathub.org/apps/collection/verified) 提供发布者验证状态、方法和发行架构。对于域名验证记录，商店会显示「已验证官网」和「验证记录」链接。人工或账号验证记录提供验证记录链接。ARM64 标签描述 Flathub 上的 Flatpak 包。网络不可用时，可显示带核验日期的签名快照 `flathub-verified.json`。GitHub/Gitee 附件通过目录签名、SHA-256、查毒和离线 KVM 审核后可在商店一键安装。

APT 查询支持银河麒麟 V10 SP1 2503、银河麒麟 V10 SP1 合作源和 [openKylin 2.0 Nile](https://build.openkylin.top/openkylin/nile)。使用发行版提供的公钥环刷新 ARM64 索引。下载器核对固定签名者、发行套件、有效日期及索引的 SHA-256，显示软件包版本、架构和签名索引入口。标签表示该包由对应发行仓库收录。

在 Linux 上以普通用户刷新，需有 `gpgv` 和 `dpkg`。openKylin 公钥环也可从该项目的 [openkylin-keyring](https://github.com/openkylin/openkylin-keyring) 获取。

```bash
python3 -B apt_catalog.py refresh kylin --keyring /usr/share/keyrings/kylin-archive-keyring.gpg
python3 -B apt_catalog.py refresh kylin-partner --keyring /usr/share/keyrings/kylin-archive-keyring.gpg
python3 -B apt_catalog.py refresh openkylin --keyring /usr/share/keyrings/openkylin-archive-keyring.gpg
python3 -B apt_catalog.py search 微信
```

缓存位于 `~/.cache/xk-store/apt/`，可复制到客机同名目录供离线浏览。下载器在读取缓存时会重验签名和哈希，无须把麒麟软件源加入客机的 APT 配置。若要为仓库候选包开放一键安装，需要登记其下载来源并完成 x-kernel 审核。

## 审核和发布

目录支持便携 ZIP 和指定厂商的 ARM64 DEB，入口须为 ARM64 ELF。目录条目示例

```json
{
  "id": "sample",
  "version": "1.0.0",
  "architecture": "aarch64",
  "title": "示例应用",
  "description": "ARM64 便携应用",
  "entry": "bin/app",
  "sha256": "<审核后记录的 64 位小写十六进制哈希>",
  "sources": []
}
```

`sources` 可填固定标签的 GitHub Release 下载地址或 Gitee Release 附件下载地址。多个地址按次序尝试，验收同一份 SHA-256。可通过 `bash build-sample.sh sample` 在 ARM64 Linux 上生成自制样例和目录草稿。

官网 DEB 条目额外指定 `"format": "deb"` 和安装包的 `package`。下载后的包名、版本、架构和 SHA-256 全部核验。安装器提取数据区到用户目录，系统级安装脚本和自启动配置不会执行。系统运行库由桌面镜像提供。

```bash
python3 -B review.py fetch spec.json app.zip
python3 -B review.py scan spec.json app.zip static.json --database /path/to/clamav/db
```

扫描端需要仍受支持的 ClamAV 和经 FreshClam 更新的官方数据库。扫描原压缩包和检查后解出的文件。命中、引擎出错、超时、证据过期或缺失均阻断发布。扫描环境与目录签名私钥应分开管理。审核报告来自管理员控制的验证流程。

将候选包、规格与静态报告传给麒麟验证主机。当前实现复用 Niri 展示实验的 QMP 和串口工具。

```bash
"$HOME/xk-latest-20261126/start-launcher.sh" --guard-t25 \
  python3 -B kvm.py spec.json app.zip static.json trial \
  --lab "$HOME/xk-latest-20261126/niri-desktop-lab"
```

验证使用 KVM、只读输入盘和一次性快照。客机不挂载网卡，以 UID 1100 安装和启动。命令行 ZIP 验证退出码。官网 DEB 必须在 Niri 中出现窗口才可以发布。报告还记录测试文件写保护和基础盘校验。

拿到 `trial/receipt.json` 后在管理员签名端执行以下命令。私钥只在签名端保管；公钥单独下发。首次生成 ED25519 密钥后复用固定公钥。

```bash
umask 077
openssl genpkey -algorithm ED25519 -out signing.pem
openssl pkey -in signing.pem -pubout -out trusted.pem
python3 -B review.py publish spec.json app.zip static.json trial/receipt.json bundle signing.pem
```

发布目录包含签名 JSON 和按 SHA-256 寻址的 ZIP 或 DEB。发布后，将完整目录放入 `store/releases/<应用ID>/`，并在 `store/trusted.pem` 放置与客机一致的发布公钥。更新现有发布时，可将新目录放在同一文件系统并原子切换路径。受限网络客机优先使用已签名的审核包，也可经宿主取得固定官网附件。宿主把通过哈希校验的官网包放入 `store/official-cache/`。每个新安装都复核实际附件。厂商更换软件包时，更新固定版本及哈希。

## 构建 Niri 离线应用盘

在含 Python 3.11+、`dpkg-deb` 和 e2fsprogs 的 Linux 构建机上执行：

```bash
python3 -B offline_apps.py build /path/to/store /path/to/niri-desktop-lab/disk/xk-offline-apps-20261201.img
```

构建读取 `store/releases/<应用ID>` 和 `store/trusted.pem`，复核签名目录的有效期、包哈希、架构和入口后预解包。输出为 ext4 磁盘和 SHA-256 校验文件。离线入口 `niri-desktop-lab/start-offline-apps.sh` 将该盘只读挂载并注册应用菜单项。用户打开预装程序时仍会验证版本对应的签名。
