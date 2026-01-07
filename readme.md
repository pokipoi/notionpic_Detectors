# Notion 外部图像检测工具

我的许多notion文章中都嵌入了连接到外部网站的图片，这有一个风险，当外部网站倒闭或者无法访问时，我的图片就无法加载导致丢失.
该工具使用notion API帮我自动检测图片是否是外部连接的,同时生成记录,记录包括图片块的连接。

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



## 使用说明

### 1. 安装依赖
~~~
pip install notion-client requests
~~~
### 2. 基本扫描
~~~
python notion_image_detector.py --id 215r6e46a7fj8031b864e019f8u39ffc
~~~
### 3. 指定工作区 URL（如果你使用自定义域名）
~~~
python notion_image_detector.py --id 215r6e46a7fj8031b864e019f8u39ffc --workspace "https://notion.yourcompany.com"
~~~
### 4. 自定义报告格式
~~~
python notion_image_detector.py --id 215r6e46a7fj8031b864e019f8u39ffc --formats "html,csv"
~~~
### 5. 指定报告文件名
~~~
python notion_image_detector.py --id 215r6e46a7fj8031b864e019f8u39ffc --output "my_report"
~~~
## HTML 报告特性

HTML 报告包含以下交互功能:

1. **排序**: 点击列标题可按该列排序
2. **搜索**: 可以搜索页面标题、URL等信息
3. **预览**: 缩略图点击可放大查看
4. **直接链接**: 可直接点击前往 Notion 编辑页面

### 如何获取 Notion 页面或数据库的 ID

1. **打开 Notion 页面或数据库**:
   - 在浏览器中打开你想要检测的页面或数据库。

2. **检查 URL**:
   - Notion 的 URL 通常类似于：
     ```
     https://www.notion.so/YourPageName-215r6e46a7fj8031b864e019f8u39ffc
     ```
   - 其中，`215r6e46a7fj8031b864e019f8u39ffc` 就是页面或数据库的 ID。

3. **复制 ID**:
   - 从 URL 中复制 ID（通常是 32 个字符的字符串）。

4. **使用 ID**:
   - 将该 ID 作为 `--id` 参数的值传递给脚本，例如：
     ```bash
     python notion_image_detector.py --id 215r6e46a7fj8031b864e019f8u39ffc
     ```

如果页面或数据库的 URL 使用了自定义域名，ID 的位置仍然相同。