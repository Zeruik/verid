# Verid · 手动检查稳定版 / Manual release check

## 检查范围 / Scope

每次检查都由使用者单独授权。默认调用返回 `disabled`，不创建网络连接、不保存偏好、不修改研究记录。只有 `consent=True` 且本机版本合法时才发送一次匿名 GET。检查器不会跟随重定向、重试、打开浏览器、获取安装文件或执行命令。

Each check requires separate approval. The default returns `disabled` before network setup. The checker persists no preference, changes no study and never follows redirects, retries, opens a browser, fetches installers or runs remote commands.

```python
from verid.updates import check_update

assert check_update("0.1.0") == {"current": "0.1.0", "status": "disabled"}
```

Consent is keyword-only. Only the boolean `True` authorizes one check. The public API takes no endpoint, account, proxy, credentials or file arguments.

## 网络与隐私 / Network and privacy

唯一请求地址为 `https://api.github.com/repos/Zeruik/verid/releases/latest`。请求中只有固定路径、主机和固定请求头，不发送本机版本号、系统信息、账号、登录凭据、研究内容、原件、路径或审查记录。版本比较在本机完成。一次检查会让网络服务看到来源 IP 和连接时间，域名解析也可能留下网络记录。若要求完全离线，请勿批准检查。

The endpoint is fixed. A direct HTTPS connection uses the system’s default trust roots and verifies the server hostname. No proxy credentials, cookies or authentication headers are supplied. The installed version, files, activity, machine name and study contents stay out of the request. GitHub can still see the source IP, connection timing and normal transport metadata. DNS resolution may also be visible on the network. Leave the check disabled for fully offline operation.

The fixed client name is `Verid`. The request asks for `application/vnd.github+json` with identity encoding, closes the connection after the response, and pins REST API version `2026-03-10`. The client uses an explicit TLS context to avoid enabling key logging from the environment. [GitHub request headers](https://docs.github.com/en/rest/using-the-rest-api/getting-started-with-the-rest-api#headers) · [API versioning](https://docs.github.com/en/rest/about-the-rest-api/api-versions) · [Python TLS contexts](https://docs.python.org/3/library/ssl.html#ssl.create_default_context)

网络套接字的超时为 4 秒。接收响应头及每一步读取响应体后还会核对经过的时间。操作系统域名解析、证书加载和正在进行的阻塞操作可能使总时长超过 4 秒。响应体上限为 256 KiB。缺少长度头时也逐段计数。压缩、重复 JSON 键、无效编码和不一致的长度会导致检查失败。

Socket timeout is four seconds. The client also checks elapsed time after response headers and each buffered read. This is not a hard wall-clock bound on DNS resolution, trust-store loading or an in-progress blocking operation. The JSON body is capped at 256 KiB, including streams of unknown length. Compressed content, duplicate keys, invalid encoding and length mismatches fail validation.

## 如何解释结果 / Interpreting results

GitHub 的最新正式发布可能与所有标签中的最高版本不同。本工具只比较接口指定的那一条。404 表示未找到公开可见的稳定发布，也可能是仓库不可见。服务故障或限流不能判定软件已经是最新版。[GitHub 最新正式发布接口](https://docs.github.com/en/rest/releases/releases#get-the-latest-release)

GitHub chooses a published release. The checker does not enumerate or rank all tags. A 404 can mean either an absent public release or a repository that is not publicly visible. [Latest release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release)

| `status` | 含义 | Meaning |
| --- | --- | --- |
| `disabled` | 未授权，未作请求 | No consent, no request |
| `available` | 远端稳定版本号较高 | The public release has a higher version |
| `current` | 版本号相同 | Both version numbers match |
| `ahead` | 本机版本号较高 | The installed version is higher |
| `not_found` | 未找到公开发布 | No release visible to this anonymous request |
| `offline` | 网络、连接或超时问题 | Transport failure or timeout |
| `certificate_error` | 无法建立或验证证书信任 | Certificate trust could not be established |
| `rate_limited` | 接口限流，等待后再手动检查 | Wait for the suggested interval before another manual check |
| `unsupported` | 版本格式、TLS 支持或 API 版本不适用 | Unsupported version format, TLS support or REST version |
| `invalid_response` | 重定向、元数据或响应格式异常 | Redirect, invalid metadata or malformed response |
| `unavailable` | 服务或访问失败 | Service or access failure |

The result includes `current` for a valid local version. Only the three successful comparisons add `latest` and `url`. Both versions are plain dotted decimals. A release tag may have one lowercase `v` prefix. Each version consists of three ASCII integer components with no leading zeroes, up to 64 characters in total. The comparison uses numeric components.

只有明确标记为非草稿、非预发布、具有有效 UTC 发布时间的记录才参与比较。数字发布编号须与同一仓库的 API 地址匹配。网页版链接须精确对应该标签，可识别官方示例省略 `tag/` 的形式。返回的链接由固定仓库地址与合格标签在本机重新拼接。响应里的说明、下载地址和错误原文都不会返回。

A release must explicitly be neither a draft nor a prerelease and have a valid UTC publication timestamp. Its numeric ID, API URL and HTML link must agree with the expected repository and tag. The client reconstructs the final link locally, discarding release prose, asset URLs and raw errors.

`rate_limited` includes `retry_after` in seconds. The checker recognizes 429 and rate-related 403 responses. It uses valid waiting hints from `Retry-After` and the exhausted quota’s `X-RateLimit-Reset`, preferring the longer delay. Unusable values or delays beyond one day produce a 60-second advisory. No automatic retry is scheduled. [GitHub rate-limit guidance](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api#exceeding-the-rate-limit)

## 验证 / Verification

从可信源码根目录执行下列测试。网络连接和 DNS 均由测试阻止。内存替身记录真实 HTTP 编码器生成的字节，并把模拟响应交给标准库解析器。测试可核对授权、请求内容、版本比较、URL、超时、限流与错误处理。正式发布后的在线连通性需由单独授权的检查确认。

Run from a trusted source checkout. The suite blocks real DNS and network connections. A memory transport records the actual request bytes and feeds fixture responses to the standard-library parser. These tests cover request construction, validation, comparisons and error handling. They do not establish live service availability.

```sh
python -B -m unittest tests.test_updates -v
```

版本匹配仅表示版本号相同。安装前另行检查发布来源、文件摘要和可用签名。不要从未知发布说明复制执行命令。

Matching version numbers do not verify installed bytes. Check release provenance, digests and any available signatures separately before installing.
