# tv-app-rpi

Raspberry Pi Zero 2W / Raspberry Pi 4 向けの EPGStation ライブ視聴専用アプリです。

既存の Android / Fire TV 向け [`tv-app`](../tv-app/) と同じく、
「チャンネル一覧画面」と「視聴画面」のみを提供します。

- デスクトップ環境（X11 / Wayland）は不要
- MPV を DRM/KMS 経由で直接フレームバッファに描画
- USB ドングル接続の TV リモコンを Linux evdev で直接読み取り

## 対象ハードウェア

- 第一目標: **Raspberry Pi Zero 2 W**
- 予備・本格運用: **Raspberry Pi 4**

> Zero 2 W はフル HD 再生で負荷が高く、Wi-Fi のみなのでカクつく可能性があります。
> その場合は Pi 4（有線 LAN 推奨）に移行してください。

## 必要なもの

- Raspberry Pi OS Lite または DietPi（GUI なし）
- Python 3.9+
- mpv
- USB ドングル TV リモコン（キーボードデバイスとして認識されるもの）
- 同一ネットワーク上の EPGStation サーバー

## インストール

1. 本リポジトリを任意の場所に配置します（例: `/opt/tv-app-rpi/`、ホームディレクトリ以下など）。
2. `install.sh` を実行します。

```bash
cd /path/to/tv-app-rpi/
./install.sh
```

`install.sh` は自身の配置ディレクトリを自動的に検出し、実行したユーザーでサービスをセットアップします。

インストール中に EPGStation の URL を尋ねられるので、実際の URL を入力してください。

3. グループ変更を反映するため、**ログアウト＆ログインまたはリブート**してください。
4. サービスを起動します。

```bash
sudo systemctl start tv-app
```

自動起動を有効にする場合（`install.sh` ですでに有効化済み）:

```bash
sudo systemctl enable tv-app
```

## 手動での実行

```bash
cd /path/to/tv-app-rpi/
./venv/bin/python -m tvapp.main
```

## 操作

### チャンネル一覧画面

| キー | 動作 |
|---|---|
| ↑ / ↓ / CH+ / CH- | チャンネル選択 |
| Enter / OK | 視聴開始 |
| Esc / Back / Home | チャンネル再読み込み |
| q | アプリ終了 |

### 視聴画面

| キー | 動作 |
|---|---|
| → / ↓ / CH+ / PAGEDOWN | 次のチャンネル |
| ← / ↑ / CH- / PAGEUP | 前のチャンネル |
| Esc / Back / Home | チャンネル一覧に戻る |
| q | チャンネル一覧に戻る |

## 設定

設定ファイル: `config.toml`

```toml
[epgstation]
base_url = "http://192.168.10.120:8888"

[player]
# Raspberry Pi Zero 2 W / Pi 4 のハードウェアデコード
hwdec = "mmal"

[input]
# USB リモコンを evdev で読み取る
evdev = true
# 特定のデバイスを指定する場合（省略可）
# evdev_device = "/dev/input/event0"
```

### ハードウェアデコードの切り替え

Pi 4 や新しいカーネルでは `hwdec = "auto"` や `hwdec = "drm"` の方が動く場合があります。
うまく再生できない場合は `config.toml` を変更してください。

```toml
[player]
hwdec = "auto"
```

### 入力デバイスの確認

USB リモコンがどの `/dev/input/event*` として認識されているか確認するには:

```bash
ls -l /dev/input/
```

または:

```bash
python3 -m evdev.evtest
```

特定デバイスを使いたい場合は `config.toml` の `evdev_device` に設定してください。

## トラブルシューティング

### evdev で Permission denied

`install.sh` 実行時に `input` グループへの追加と再ログインが必要です。

```bash
sudo usermod -aG input $USER
# 再ログイン
```

### mpv が真っ暗なままや応答しない

- DRM/KMS コンテキストは TTY コンソール上でしか動作しません。
- サービスファイルでは `TTYPath=/dev/tty1` を指定しています。
- 手動実行時は仮想コンソール（`Ctrl+Alt+F1` など）で実行してください。

### 再生がカクつく（Zero 2 W）

- EPGStation のライブストリーム設定で低ビットレートの `mode` があれば使用します。
- `config.toml` の `player.stream_modes` で試す順番を変更できます。
- Wi-Fi 混雑を避け、可能なら Pi 4 + 有線 LAN を使用してください。

### ログの確認

```bash
sudo journalctl -u tv-app -f
```

## ファイル構成

```
tv-app-rpi/
├── tvapp/
│   ├── __init__.py
│   ├── api.py          # EPGStation API クライアント
│   ├── config.py       # 設定読み込み
│   ├── input.py        # リモコン / キーボード入力
│   ├── main.py         # メインループ
│   ├── player.py       # MPV 制御
│   └── ui.py           # curses チャンネル一覧 UI
├── config.toml         # ユーザー設定
├── requirements.txt    # Python 依存
├── tv-app.service      # systemd サービス
├── install.sh          # インストールスクリプト
└── README.md
```

## ライセンス

MIT
