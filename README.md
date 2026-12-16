# 英语采访稿

只需编辑 `interview.md`。PDF 生成在 `output/pdf/interview.pdf`，重新导出会更新同一个文件。

## 更新 PDF

- 在 Mac 的访达中双击 `export_pdf.command`，或在项目目录运行 `./export_pdf.command`。
- 连续改稿时，在项目目录运行 `./export_pdf.command --watch`。保持终端打开，每次保存后自动导出。按 Control + C 停止。

## 台词与批注

沿用现有的二级话题标题和三级版本标题。每个版本从新的一页开始，长稿优先在两组问答之间分页。
标题固定为 26 磅，角色标记和台词为 14 磅，批注为 10 磅。篇幅增加时字号保持不变。
角色名用大写字母和英文冒号。提问者的台词用黑字和浅金色底框，角色标记在框外。回答者的台词用酒红色，批注加粗、无框。
导出时按版本标题区分角色。`SRY answers` 由 J 提问，`JYZ answers` 由 S 提问，`Anyone answers` 由 A 提问。其他版本默认由第一个发言的人提问。
同一个人接着说时不用重复角色名。在上一行末尾加反斜杠 `\` 可以指定换行，其余文字随页宽折行。
批注紧跟对应台词，单独一行，用两对星号包住。可选问答前单独写一行 `- optional`。

```markdown
## Sports

### SRY answers

J: Hey! Are you off to practice?

**（保留在上一句下面的批注）**

S: Yeah, I'm playing badminton with friends.\
We've got a tournament tomorrow.
```

## 运行环境

使用 macOS 自带的 Times New Roman 和宋体。启动脚本会查找项目虚拟环境、Codex 自带的 Python 和系统 Python。当前这台 Mac 可以直接运行。
如果换到缺少 ReportLab 的 Mac，在项目目录执行一次以下命令。

```sh
python3 -m venv .venv
.venv/bin/python3 -m pip install reportlab
```
