# SVG Image 定义

各动作的版本归属、空值和冲突码见[数据库版本与保存判定](native-definition-versions.md)。

SVG Image 使用 HTML 的读写入口和原生 Content 管理器，kind=image。版本来自 PSCONTDEFN（CONTTYPE=1，ALTCONTNUM=1）的 VERSION。clone 的 expectedSourceVersion 为源图原始数字，expectedVersion 为目标缺席时的显式 null。BLOB 指纹用来核对克隆内容。2.1.2 随包工程的两个处理类调用 NativeAdapter.ImageBlobFingerprint，改用 Java 计算 SHA-256。四组图像的主图和翻译指纹与原实现一致。新旧处理类和公共适配器应随同一工程迁移。

先在同一环境读取源 SVG 和不存在的目标，使用两份原始结构快照。原生 Content 管理器对 Image 返回空的 `ContStrData`。判断复制是否完整时，分别比较源和目标的 `blobFingerprint`、`translationBlobFingerprint`。这两个指纹的输入含不同的语言键和分段信息，不能互相比较来判断中英文图片字节是否相同。

```powershell
python scripts/peoplesoft_api.py image struct C_REFRESH --output source-image.json
python scripts/peoplesoft_api.py image struct C_XI_REFRESH --output target-absent.json
python scripts/peoplesoft_api.py image clone C_XI_REFRESH --source C_REFRESH --source-snapshot source-image.json --snapshot target-absent.json --project C_XI_261031 --dry-run
python scripts/peoplesoft_api.py image clone C_XI_REFRESH --source C_REFRESH --source-snapshot source-image.json --snapshot target-absent.json --project C_XI_261031
```

## 核对结果

- `--dry-run` 只构建原生对象并预览属性，跳过 `SaveNewDefn`。成功时 `sourceUnchanged` 和 `targetAbsent` 为真，`saved`、`blobCopyVerified`、`projectRegistered` 为假。此时指纹对应缺席目标，`verified=true` 只确认预演检查通过。
- 实际克隆时，服务端先保存新目标并核对主图。若原生保存遗漏语言头或内容，在同一事务内按源图恢复对应语言行，分别返回 `languageHeadersRestored`、`languageContentRestored`。校验失败回滚。仅支持完整复制单一 SVG，不接受独立译文或属性补丁。
- CLI 在请求前后核对源版本及两组指纹。真实保存还要核对响应、目标回读版本及两组指纹，然后登记类型 49、名称和 `1`。确认 `saved`、`blobCopyVerified` 和 `projectRegistered` 均为真。响应异常或登记失败先回读目标和工程，再判断是否只需补登记。
- 8.60 实测 `CONTSTYLE=900` 的 SVG 在 AD 的 Export Image 和 Copy To File 中可能只包含基准字节，即使 XML 有英文块。迁移后另核目标库语言头与内容。不能由 AD 预览、标签或复制成功推断跨库迁移完整。

保持 `MetaData:Read:OperHtmlDefn`、`MetaData:Write:OperHtmlDefn`、`Utility:NativeAdapter` 与 CLI 配套。语言行修复需使用更新后的写入类。HTML 与 SVG 共用已有操作权限。权限错误须处理实际授权，禁止用通用 SQL 接口写入。
