# ESPAR 1.0.0　Windows x64 試験

対象は展開して使う Windows x64 版です。通常起動は **ESPAR.exe** です。Python や Java を別にインストールする必要はありません。ZIP 全体を短いローカルパスに展開してください。EXE だけを取り出すと起動できません。開発候補は未署名です。

## 試験前に確認すること

Mac 側から受け取った完全な Git SHA、ZIP の SHA-256 と照合します。作業フォルダ直下に ZIP を置いた場合の PowerShell の例です。展開先は空の新しいフォルダにします。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\ESPAR-1.0.0-windows-x64.zip
Expand-Archive -LiteralPath .\ESPAR-1.0.0-windows-x64.zip -DestinationPath .\candidate
Set-Location .\candidate\ESPAR
Get-Content -LiteralPath .\BUILD.txt
.\Check_Windows.cmd --batch
```

Check_Windows.cmd は同梱環境で自動テストと合成例の GUI 操作を行います。結果は evidence 以下の新規フォルダに保存します。終了コード、失敗・スキップ数、GUI ログを別々に確認します。通常の EXE 起動は別に試験してください。

## 実機での確認

| 項目 | 確認する結果 |
|---|---|
| 通常起動 | Explorer から ESPAR.exe を開く。起動時の警告、初回時間、終了と再起動を記録する。端末の保護機能や組織ポリシーは変更しない。 |
| 文字・サイズ | 100% で Arial 13 論理 px、標準 1150 × 850。小さい画面では初期サイズが収まること。表示倍率を変えた別プロセスでもボタン、入力、単位、タブが読めること。 |
| ヘルプ | Help で日英 PDF 各4ページを開き、版、ダウンロード案内とリンク、図、MS ゴシックと Arial を確認する。 |
| 合成例 | Help の Create demo… で日本語と空白を含むフォルダに生成。3つのマップと相関図、Data and inputs の内容、2本の CUBE の再読込を確認する。 |
| 3D 操作 | 回転・ズーム、Stick と Ball and stick、透明度、色範囲の連動と解除、滑らかなバー、個別保存と Save all を比較する。 |
| 数値 | 同じ頂点の積、極値、CSV と TXT の再読込、独立した X・Y の目盛り、軸外点と全点統計、PNG サイズ・dpi、JVXL 再読込の近似表示を確認する。 |
| 失敗時 | 入力不足・不正な範囲で停止せずに訂正できること。同名出力で既存ファイルが変わらないこと。正常終了後に実行した描画プロセスが残らないこと。 |

実機の合否、確認した候補、環境、操作と再現方法、証跡のローカル保管先、残件を報告します。不具合修正後は新しい ZIP の SHA-256 を確認して再試験します。正式公開は別途判断します。研究資料、計算出力、画面写真、試験ログはリポジトリやリリース草稿に載せません。

## ビルド担当者向け

Mac 上で [環境構築](LOCAL_MAC_JA.md) と Mac ビルドを済ませてから、同じソース、Jmol、PDF とライセンス文を使います。変更を確認してコミット後、`python -m pip install ziglang==0.14.1` と `python -m tools.build_windows --out dist/win-x64` を実行します。uv と pip で対象プラットフォーム用のパッケージを取得します。再現確認時には新規のキャッシュと出力先を指定できます。Windows の起動結果は実機でのみ判定します。
