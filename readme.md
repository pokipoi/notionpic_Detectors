# Notion 外部图像检测工具（增强版）

根据您的需求，我已创建了增强版的 Notion 外部图像检测工具，专注于全面的检测和详细的报告生成，不再尝试自动替换图片。

## 主要功能和改进

### 全面的扫描能力

- 同时支持页面和数据库扫描
- 递归处理子页面、子数据库和嵌套块
- 防止循环引用导致的无限递归

### 详细的外部图片检测

- 精确识别所有外部图像块
- 记录图片所在的页面信息、块 ID 和外链 URL

### 多格式报告生成

- **JSON**: 结构化数据，方便程序处理
- **CSV**: 易于在 Excel 中查看和处理
- **Markdown**: 友好的阅读格式，包含图片预览
- **HTML**: 交互式报告，支持排序和搜索功能

### 可点击链接

- 生成直接链接到 Notion 页面和块的 URL
- 用户可以一键跳转到需要替换的图片位置

### 完全删除了图片上传功能

- 专注于检测和报告，不再尝试自动替换

## 使用说明

### 1. 安装依赖

pip install notion-client requests

### 2. 基本扫描

python notion_image_detector.py --id 21576e46a7f78031b864e019f8639ffc

### 3. 指定工作区 URL（如果你使用自定义域名）

python notion_image_detector.py --id 21576e46a7f78031b864e019f8639ffc --workspace "https://notion.yourcompany.com"

### 4. 自定义报告格式

python notion_image_detector.py --id 21576e46a7f78031b864e019f8639ffc --formats "html,csv"

### 5. 指定报告文件名

python notion_image_detector.py --id 21576e46a7f78031b864e019f8639ffc --output "my_report"

## HTML 报告特性

HTML 报告包含以下交互功能:

1. **排序**: 点击列标题可按该列排序
2. **搜索**: 可以搜索页面标题、URL等信息
3. **预览**: 缩略图点击可放大查看
4. **直接链接**: 可直接点击前往 Notion 编辑页面