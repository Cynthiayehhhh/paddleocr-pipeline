# PaddleOCR网页版文档清洗与分片工具

**版本：v0.2**

用于对 PaddleOCR 识别的 Markdown 文档进行自动化清洗、标题重构、目录比对、连续性检查和智能分片，用于知识库构建前的文档数据清洗。
当前版本仅支持理论书类和杂志类，其他类型文档有待后续扩展。
适用于.md文档。

## 功能特性

### 1. 文档清洗（`batch`）
- 去除作者、出版信息、封面等无关内容
- 删除图名、图片、多余脚标
- 修复跨行断句，合并断裂段落
- 校正全半角字符、错误空格
- 自动去除标题页码粘连（杂志类常见）
- 自动检测文档类型（杂志/理论书）并应用不同的标题重构 pipeline

### 2. 统一检查（`unified`）
- **目录比对**：检测疑似缺失、疑似多余、需人工比对的标题
- **连续性检查**：检查一级/二级标题编号是否连续
- 合并为一个统一报告，支持人工确认标记
- 已确认的条目自动过滤，不再重复报告

### 3. 智能分片（`chunk`）
- **杂志类**：按论文（一级标题）分片
- **理论书类**：按章计算 token 密度，低密度按章分片，高密度按节分片
- 输出文件名格式：`书名_章节名.md`
- 生成 JSON 汇总报告和 Excel 可视化报告

## 工作流程

```
原始 MD 文件
    ↓
batch 清洗 → cleaned.md
    ↓
unified 检查 → 统一报告（人工确认）
    ↓（确认无误后）
chunk 分片 → 分片文件夹 + 汇总报告
```

**检查点说明**：unified 检查后会停下来，需要你在报告的"确认"列填写 `1` 标记已确认的条目，然后运行 `approve` 命令保存。全部通过后再运行 chunk。

## 安装

无需额外安装，直接使用 Python 3.10+ 运行：

```bash
cd script_v01
python -m script_v01 <命令> [参数...]
```

## CLI 命令

| 命令 | 用法 | 说明 |
|------|------|------|
| `batch` | `batch <src_dir> <out_dir>` | 批量清洗原始 MD 文件 |
| `unified` | `unified <src_dir> <cleaned_dir> <report_dir>` | 合并目录比对 + 连续性检查 |
| `approve` | `approve <report_path>` | 扫描报告中的 `1` 标记并保存 |
| `chunk` | `chunk <cleaned_dir> <output_dir>` | 智能分片 |
| `check` | `check <src_dir> <cleaned_dir> <report_dir>` | 仅目录比对（旧版） |
| `continuity` | `continuity <cleaned_dir> <report_dir>` | 仅连续性检查（旧版） |
| `strip-pages` | `strip-pages <cleaned_dir>` | 去除标题页码粘连（已集成到 batch） |

## 使用示例

```bash
# 1. 清洗
python -m script_v01 batch test_list test0707/test_new_cleaned

# 2. 检查
python -m script_v01 unified test_list test0707/test_new_cleaned test0707/check_reports

# 3. 在 test0707/check_reports/unified_report.md 中标记确认
#    对确认无误的行，在"确认"列填写 1

# 4. 保存确认状态
python -m script_v01 approve test0707/check_reports/unified_report.md

# 5. 重新检查（已确认的条目自动过滤）
python -m script_v01 unified test_list test0707/test_new_cleaned test0707/check_reports

# 6. 全部通过后，分片
python -m script_v01 chunk test0707/test_new_cleaned test0707/test_chunk
```

## 项目结构

```
.
├── script_v01/              # 主脚本包
│   ├── __main__.py          # CLI 入口
│   ├── pipeline.py          # 清洗流程
│   ├── preprocess.py        # 预处理（去噪、标点校正）
│   ├── headings.py          # 标题重构与强制降级
│   ├── toc.py               # 目录解析
│   ├── checker.py           # 目录比对
│   ├── continuity.py        # 连续性检查
│   ├── unified.py           # 统一报告
│   ├── approved.py          # 人工确认状态管理
│   ├── chunking.py          # 智能分片
│   ├── config.py            # 常量与正则配置
│   └── utils.py             # 通用工具函数
├── test_list/               # 原始 OCR 识别结果（输入）
├── test_new_cleaned/        # 清洗后的文件（中间产物）
├── test_chunks/             # 分片结果（输出）
└── test0707/                # 完整测试流程输出
    ├── test_new_cleaned/
    ├── check_reports/
    └── test_chunk/
```

## 配置参数

关键参数集中在 `script_v01/config.py`：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `CHUNK_TOKEN_THRESHOLD` | 1024 | 分片 token 阈值，超过按节分片 |
| `MAGAZINE_L1_THRESHOLD` | 20 | 杂志判断：一级标题数量阈值 |
| `MAGAZINE_L2_RATIO` | 5 | 杂志判断：二级/一级标题比例阈值 |
| `MIN_SUBSTRING_MATCH_LEN` | 6 | 标题模糊匹配最小长度 |

## 版本历史

### v0.2
- 新增统一报告（unified），合并目录比对与连续性检查
- 新增人工确认机制（approved.json），支持标记过滤
- 新增智能分片（chunk），杂志/理论书差异化策略
- 新增标题页码粘连自动去除
- 优化硬编码提取到 config.py
- 减少逻辑冗余，简化确认标记（仅支持 `1`）

### v0.1
- 基础清洗、标题重构、目录比对功能
