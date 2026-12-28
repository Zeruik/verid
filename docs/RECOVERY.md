# Backup and rollback · 全库备份与回退

Development workflow on top of 0.1.7. The published 0.1.7 binaries have CLI backup and restore only. Versions 0.1.6 and 0.1.7 both use SQLite schema 1. The event vocabulary determines the boundary.

本功能在 0.1.7 之后的开发分支中。已发布的 0.1.7 仅有命令行备份与恢复。0.1.6 和 0.1.7 都使用架构版本 1，但可识别的事件类型不同。

1. **Before recording** open Event history → Backup and rollback. This verifies the entire local ledger, including other studies. Choose **Back up entire ledger**, review the scope and approve once. Unchecking the box or cancelling before submission writes nothing. Another study appending an event invalidates the preview.
2. Copy the event count, ledger head and file SHA-256 from the receipt to a separate trusted location. Keep an independent secure copy of the verified database. The folder shown is relative to your current data directory. It shares the same disk and does not protect against failure of that disk. All copies are unencrypted and contain originals and notes. No automatic upload.
3. **After recording**, keep a full backup of the current ledger. Inspect the omitted range before considering a historical copy. It ends immediately before the first event outside the known 0.1.6 vocabulary in **any study**. This includes a statistic later withdrawn. All subsequent events, even ordinary file imports, are absent. Counts cover the entire range. The dialog lists the first 20 omitted events by study and sequence. No part of this operation switches or edits the active database.
4. **Recover earlier history** constructs a separate database from the retained event tuples and only their referenced objects. It requires an intact current ledger. It preserves that earlier chain head and does not reproduce original SQLite file layout, UI preferences or later history. This is a reconstructed prefix, never a lossless downgrade. Compatibility is inferred locally. No older executable is discovered or run. Use a trusted target reader to verify the copy independently.
5. From the data directory, substitute the folder and head shown on the receipt below. Check the file hash before use. A matching head binds events and referenced content, not every byte of the SQLite file. Only open trusted local Verid copies. An independently retained digest helps detect substitution. It cannot prove research authenticity.

```text
verid check --data-dir COPY_FOLDER
verid serve --read-only --data-dir COPY_FOLDER
verid restore COPY_FOLDER/verid.sqlite3 --expect-head RECORDED_HEAD --data-dir NEW_FOLDER
```

Use the target reader for the first two commands. Compare the event count and head before opening read-only. Use the new build for the last command. Specify a fresh destination. Older readers lack the optional head check. Do not point 0.1.6 at the modern ledger. Its study_corrupt message on new events does not by itself establish corruption.

1. **首次记录前**，在「审计历史 → 全库备份与回退」核验所有研究，选择「备份当前全库」。核对范围后单独批准。提交前取消或撤回勾选不会生成副本。其他研究新增事件也会让预览失效。
2. 单独保管回执中的事件数、事件摘要和文件 SHA-256。按回执相对位置找到副本，另存到可信的独立介质。同盘副本不能防止磁盘损坏。副本未加密，可能含全部研究、原件与批注，不会自动发送。
3. **已经记录后**，先保存最新完整备份。查看旧版缺失范围，再决定是否「重建旧版历史副本」。例如首条列统计为 #3，#5 撤销，#7 导入另一版本，#8 切回原版。生成的历史副本只含 #1–#2，缺少 #3–#8，连其他项目后续新增的研究也不保留。分类数量覆盖全部缺失，明细最多显示前 20 条。
4. 重建要求现库完整。只复制原事件和当时所引用的对象，保留历史事件摘要，不保留后续变化、界面偏好或旧数据库的二进制布局。当前库继续作为权威记录。程序按已知事件判断，不搜索或自动运行旧版。不可据此宣称无损降级。
5. 在数据目录下用回执值替换上例占位符。先比对文件摘要，用目标版本执行前两条命令，事件数与摘要一致才只读打开。第三条命令需使用本开发版，将可信副本恢复到新的目录。事件摘要约束历史与引用内容，不能代替整个文件的字节比对。不要把当前库交给 0.1.6 打开，它对新事件提示 study_corrupt 并不能单独证明损坏。

## Failure and privacy · 故障与隐私

The GUI requires a private local filesystem supporting hard links. It creates a new directory and verifies a pending database before publishing its final filename. Existing destinations are never replaced. After interruption, isolate any incomplete directory, including pending.sqlite3. Preserve the original. Use the CLI backup command with a different new filename if needed. On a damaged current ledger, recover only from a separately trusted backup into a new directory. Never publish databases, local receipts or private paths.

界面要求私有本地文件系统支持硬链接。通过核验后才生成正式文件名。重名拒绝覆盖。若中断，隔离残留目录与 pending.sqlite3，不使用未确认的文件。保留原库，可通过命令行 backup 指定其他新文件。现库受损时，从另存的可信备份恢复到新目录。不得公开数据库、私有回执或本地路径。
