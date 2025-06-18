import os
import json
import requests
import time
from datetime import datetime
from typing import Dict, List, Optional, Set
import logging
import argparse
import sys
from pathlib import Path
from notion_client import Client as NotionClient
import csv

# 尝试导入配置文件
try:
    from config import NOTION_API_KEY, database_id as DEFAULT_DATABASE_ID
except ImportError:
    NOTION_API_KEY = None
    DEFAULT_DATABASE_ID = None

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("notion_image_detector.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 创建控制台记录器
console_logger = logging.getLogger("console")
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
console_logger.addHandler(console_handler)
console_logger.setLevel(logging.INFO)

def create_result_folder():
    # 创建基于日期时间的文件夹名（精确到秒）
    date_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    # 创建完整路径
    folder_path = os.path.join('result', date_str)
    
    # 确保文件夹存在
    os.makedirs(folder_path, exist_ok=True)
    
    return folder_path

class NotionImageDetector:
    def __init__(self, token: str, notion_workspace: str = ""):
        """
        初始化 Notion API 客户端
        
        Args:
            token: Notion API 令牌
            notion_workspace: Notion 工作区域URL，用于生成可点击链接
        """
        self.token = token
        self.client = NotionClient(auth=token)
        
        # 工作区URL，用于构建可点击链接
        self.notion_workspace = notion_workspace.rstrip('/')
        if not self.notion_workspace:
            self.notion_workspace = "https://www.notion.so"
            
        # 记录处理过的页面，避免循环
        self.processed_pages = set()
            
        # 初始化报告
        self.report = {
            "scan_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "database_scanned": [],
            "external_images": []
        }

    def clean_id(self, id_str: str) -> str:
        """清理 Notion ID 格式"""
        # 移除特殊字符
        clean_id = id_str.replace('-', '')
        
        # 标准化为 UUID 格式 (8-4-4-4-12)
        if len(clean_id) == 32:
            return f"{clean_id[0:8]}-{clean_id[8:12]}-{clean_id[12:16]}-{clean_id[16:20]}-{clean_id[20:32]}"
        
        return id_str
        
    def generate_notion_link(self, block_id: str, page_title: str = "Unknown Page") -> str:
        """生成可点击的 Notion 链接"""
        # 确保ID标准化
        formatted_id = self.clean_id(block_id)
        # 创建链接
        return f"{self.notion_workspace}/{formatted_id.replace('-', '')}"

    def get_page_title(self, page_id: str) -> str:
        """获取页面标题"""
        try:
            page_data = self.client.pages.retrieve(page_id=page_id)
            
            # 尝试从不同属性获取标题
            title = "Untitled"
            if "properties" in page_data:
                props = page_data["properties"]
                # 尝试获取标题属性（可能在不同的键中）
                if "title" in props and props["title"].get("title"):
                    title_parts = props["title"]["title"]
                    if title_parts:
                        title = "".join(part.get("plain_text", "") for part in title_parts)
                elif "Name" in props and props["Name"].get("title"):
                    title_parts = props["Name"]["title"]
                    if title_parts:
                        title = "".join(part.get("plain_text", "") for part in title_parts)
            
            return title
        except Exception as e:
            console_logger.error(f"Error getting page title: {str(e)}")
            return "Untitled Page"
    
    def is_database(self, id_str: str) -> bool:
        """检查ID是否为数据库"""
        try:
            # 尝试查询数据库
            self.client.databases.retrieve(database_id=id_str)
            return True
        except:
            return False

    def get_database_pages(self, database_id: str) -> List[Dict]:
        """获取数据库中的所有页面"""
        try:
            console_logger.info(f"Querying database: {database_id}")
            
            results = []
            has_more = True
            start_cursor = None
            
            while has_more:
                if start_cursor:
                    response = self.client.databases.query(
                        database_id=database_id,
                        start_cursor=start_cursor
                    )
                else:
                    response = self.client.databases.query(database_id=database_id)
                
                results.extend(response.get("results", []))
                has_more = response.get("has_more", False)
                start_cursor = response.get("next_cursor")
            
            return results
        except Exception as e:
            console_logger.error(f"Failed to query database {database_id}: {str(e)}")
            return []
        
    def get_block_children(self, block_id: str) -> List[Dict]:
        """获取块的子块"""
        try:
            results = []
            has_more = True
            start_cursor = None
            
            while has_more:
                if start_cursor:
                    response = self.client.blocks.children.list(
                        block_id=block_id,
                        start_cursor=start_cursor
                    )
                else:
                    response = self.client.blocks.children.list(block_id=block_id)
                
                results.extend(response.get("results", []))
                has_more = response.get("has_more", False)
                start_cursor = response.get("next_cursor")
            
            return results
        except Exception as e:
            console_logger.error(f"Failed to get block children for {block_id}: {str(e)}")
            return []
    
    def is_external_image(self, block: Dict) -> bool:
        """判断是否为外部图片"""
        if block.get("type") != "image":
            return False
            
        image_block = block.get("image", {})
        return image_block.get("type") == "external"
    
    def get_external_image_url(self, block: Dict) -> Optional[str]:
        """获取外部图片 URL"""
        if not self.is_external_image(block):
            return None
            
        return block.get("image", {}).get("external", {}).get("url")
    
    def process_page(self, page_id: str, page_title: str = "", parent_type: str = "", parent_id: str = "") -> None:
        """处理单个页面中的所有块"""
        # 避免重复处理
        if page_id in self.processed_pages:
            return
            
        self.processed_pages.add(page_id)
        
        # 获取页面标题（如果未提供）
        if not page_title:
            page_title = self.get_page_title(page_id)
        
        console_logger.info(f"Scanning page: {page_title} ({page_id})")
        
        # 获取页面中的所有块
        blocks = self.get_block_children(page_id)
        self.process_blocks(blocks, page_id, page_title)

    def process_database(self, database_id: str) -> None:
        """处理数据库及其所有页面"""
        if database_id in self.processed_pages:
            return
            
        self.processed_pages.add(database_id)
        console_logger.info(f"Processing database: {database_id}")
        
        # 记录已扫描的数据库
        self.report["database_scanned"].append({
            "database_id": database_id,
            "scan_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
        # 获取数据库中的所有页面
        pages = self.get_database_pages(database_id)
        
        for page in pages:
            page_id = page.get("id")
            page_title = self.get_page_title(page_id)
            
            # 处理页面
            self.process_page(page_id, page_title, "database", database_id)
    
    def process_blocks(self, blocks: List[Dict], parent_id: str, parent_title: str) -> None:
        """处理块，检测外部图片和子页面/数据库"""
        for block in blocks:
            block_id = block.get("id")
            block_type = block.get("type")
            
            # 检查是否为外部图片
            if self.is_external_image(block):
                image_url = self.get_external_image_url(block)
                
                # 生成图片块的直接链接
                block_link = self.generate_notion_link(block_id)
                parent_link = self.generate_notion_link(parent_id)
                
                # 记录外部图片信息
                image_info = {
                    "block_id": block_id,
                    "block_link": block_link,
                    "page_id": parent_id,
                    "page_title": parent_title,
                    "page_link": parent_link,
                    "url": image_url,
                    "detected_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                
                self.report["external_images"].append(image_info)
                console_logger.info(f"Found external image: {image_url}")
                console_logger.info(f"  In page: {parent_title}")
                console_logger.info(f"  Block link: {block_link}")
            
            # 处理子页面和嵌套数据库
            if block_type == "child_page":
                page_id = block_id
                page_title = block.get("child_page", {}).get("title", "Untitled")
                
                console_logger.info(f"Found child page: {page_title}")
                self.process_page(page_id, page_title, "page", parent_id)
            
            elif block_type == "child_database":
                db_id = block_id
                db_title = block.get("child_database", {}).get("title", "Untitled Database")
                
                console_logger.info(f"Found child database: {db_title}")
                self.process_database(db_id)
                
            # 递归处理有子块的块
            elif block.get("has_children", False):
                child_blocks = self.get_block_children(block_id)
                self.process_blocks(child_blocks, parent_id, parent_title)
    
    def scan_page(self, page_id: str) -> Dict:
        """扫描单个页面"""
        console_logger.info(f"Starting to scan page: {page_id}")
        self.process_page(page_id)
        return self.report
    
    def scan_database(self, database_id: str) -> Dict:
        """扫描数据库及其所有页面"""
        console_logger.info(f"Starting to scan database: {database_id}")
        self.process_database(database_id)
        return self.report
    
    def scan_item(self, item_id: str) -> Dict:
        """扫描项目（页面或数据库）"""
        console_logger.info(f"Starting scan of item: {item_id}")
        
        # 检查是否为数据库
        if self.is_database(item_id):
            return self.scan_database(item_id)
        else:
            return self.scan_page(item_id)
    
    def save_report_json(self, filename: Optional[str] = None) -> str:
        """保存报告到JSON文件"""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"notion_image_report_{timestamp}.json"
            
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.report, f, ensure_ascii=False, indent=2)
            
        console_logger.info(f"JSON report saved to: {filename}")
        return filename
    
    def save_report_csv(self, filename: Optional[str] = None) -> str:
        """保存报告到CSV文件（更易于阅读和点击链接）"""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"notion_image_report_{timestamp}.csv"
        
        with open(filename, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            # 写入标题行
            writer.writerow([
                "Page Title", 
                "Page Link", 
                "Block Link (Click to Edit)", 
                "External Image URL", 
                "Detection Time"
            ])
            
            # 写入数据行
            for image in self.report["external_images"]:
                writer.writerow([
                    image["page_title"],
                    image["page_link"],
                    image["block_link"],
                    image["url"],
                    image["detected_time"]
                ])
        
        console_logger.info(f"CSV report saved to: {filename}")
        return filename
    
    def save_report_markdown(self, filename: Optional[str] = None) -> str:
        """保存报告到Markdown文件（格式良好，带链接）"""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"notion_image_report_{timestamp}.md"
        
        with open(filename, 'w', encoding='utf-8') as f:
            # 写入标题
            f.write("# Notion External Image Report\n\n")
            f.write(f"Scan Time: {self.report['scan_time']}\n\n")
            f.write(f"Total Images Found: {len(self.report['external_images'])}\n\n")
            
            # 写入数据库信息
            if self.report["database_scanned"]:
                f.write("## Scanned Databases\n\n")
                for db in self.report["database_scanned"]:
                    f.write(f"* Database ID: `{db['database_id']}`\n")
                f.write("\n")
            
            # 写入图片信息
            f.write("## External Images\n\n")
            
            for i, image in enumerate(self.report["external_images"], 1):
                f.write(f"### {i}. Image in {image['page_title']}\n\n")
                f.write(f"* **Page**: [{image['page_title']}]({image['page_link']})\n")
                f.write(f"* **Block**: [Click to edit]({image['block_link']})\n")
                f.write(f"* **External URL**: {image['url']}\n")
                f.write(f"* **Detected**: {image['detected_time']}\n")
                
                # 添加图片预览
                f.write(f"\n![Preview]({image['url']})\n\n")
                f.write("---\n\n")
        
        console_logger.info(f"Markdown report saved to: {filename}")
        return filename

    def save_report_html(self, filename: Optional[str] = None) -> str:
        """保存报告到HTML文件（交互式，可排序）"""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"notion_image_report_{timestamp}.html"
        
        # 创建基本的HTML报告
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Notion External Image Report</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }
        h1 { color: #2e75b5; }
        h2 { color: #5b9bd5; margin-top: 30px; }
        table { border-collapse: collapse; width: 100%; margin-top: 20px; }
        th, td { border: 1px solid #ddd; padding: 8px 12px; text-align: left; }
        th { background-color: #f2f2f2; cursor: pointer; }
        tr:hover { background-color: #f5f5f5; }
        .image-preview { max-width: 200px; max-height: 100px; cursor: pointer; }
        .modal { display: none; position: fixed; z-index: 1; left: 0; top: 0; width: 100%; height: 100%; 
                overflow: auto; background-color: rgba(0,0,0,0.9); }
        .modal-content { margin: auto; display: block; max-width: 80%; max-height: 80%; }
        .close { position: absolute; top: 15px; right: 35px; color: #f1f1f1; font-size: 40px; font-weight: bold; }
        .search { margin: 20px 0; padding: 8px; width: 300px; }
    </style>
</head>
<body>
    <h1>Notion External Image Report</h1>
""")
            
            f.write(f"<p><strong>Scan Time:</strong> {self.report['scan_time']}</p>")
            f.write(f"<p><strong>Total Images Found:</strong> {len(self.report['external_images'])}</p>")
            
            # 添加搜索功能
            f.write("""
    <input type="text" id="searchInput" class="search" placeholder="Search for pages, URLs...">
""")
            
            # 添加表格
            f.write("""
    <table id="imageTable">
        <thead>
            <tr>
                <th onclick="sortTable(0)">Page Title ↕</th>
                <th onclick="sortTable(1)">Block Link</th>
                <th onclick="sortTable(2)">External URL</th>
                <th onclick="sortTable(3)">Detection Time</th>
                <th>Preview</th>
            </tr>
        </thead>
        <tbody>
""")
            
            # 添加表格内容
            for image in self.report["external_images"]:
                f.write(f"""
            <tr>
                <td><a href="{image['page_link']}" target="_blank">{image['page_title']}</a></td>
                <td><a href="{image['block_link']}" target="_blank">Edit Block</a></td>
                <td><code>{image['url']}</code></td>
                <td>{image['detected_time']}</td>
                <td><img src="{image['url']}" class="image-preview" onclick="showModal(this.src)"></td>
            </tr>""")
            
            f.write("""
        </tbody>
    </table>
    
    <!-- 图片预览模态框 -->
    <div id="imageModal" class="modal">
        <span class="close" onclick="closeModal()">&times;</span>
        <img class="modal-content" id="modalImage">
    </div>

    <script>
        // 排序表格
        function sortTable(n) {
            var table, rows, switching, i, x, y, shouldSwitch, dir, switchcount = 0;
            table = document.getElementById("imageTable");
            switching = true;
            dir = "asc"; 
            while (switching) {
                switching = false;
                rows = table.rows;
                for (i = 1; i < (rows.length - 1); i++) {
                    shouldSwitch = false;
                    x = rows[i].getElementsByTagName("TD")[n];
                    y = rows[i + 1].getElementsByTagName("TD")[n];
                    if (dir == "asc") {
                        if (x.innerText.toLowerCase() > y.innerText.toLowerCase()) {
                            shouldSwitch = true;
                            break;
                        }
                    } else if (dir == "desc") {
                        if (x.innerText.toLowerCase() < y.innerText.toLowerCase()) {
                            shouldSwitch = true;
                            break;
                        }
                    }
                }
                if (shouldSwitch) {
                    rows[i].parentNode.insertBefore(rows[i + 1], rows[i]);
                    switching = true;
                    switchcount ++;      
                } else {
                    if (switchcount == 0 && dir == "asc") {
                        dir = "desc";
                        switching = true;
                    }
                }
            }
        }
        
        // 图片预览
        function showModal(src) {
            document.getElementById('imageModal').style.display = "block";
            document.getElementById('modalImage').src = src;
        }
        
        function closeModal() {
            document.getElementById('imageModal').style.display = "none";
        }
        
        // 搜索功能
        document.getElementById('searchInput').addEventListener('keyup', function() {
            var input, filter, table, tr, tds, i, j, txtValue, found;
            input = document.getElementById('searchInput');
            filter = input.value.toUpperCase();
            table = document.getElementById('imageTable');
            tr = table.getElementsByTagName('tr');
            
            for (i = 1; i < tr.length; i++) {
                tds = tr[i].getElementsByTagName('td');
                found = false;
                
                for (j = 0; j < tds.length; j++) {
                    if (tds[j]) {
                        txtValue = tds[j].textContent || tds[j].innerText;
                        if (txtValue.toUpperCase().indexOf(filter) > -1) {
                            found = true;
                            break;
                        }
                    }
                }
                
                if (found) {
                    tr[i].style.display = "";
                } else {
                    tr[i].style.display = "none";
                }
            }
        });
    </script>
</body>
</html>
""")
            
        console_logger.info(f"HTML report saved to: {filename}")
        return filename

def main():
    parser = argparse.ArgumentParser(description='Detect external images in Notion')
    parser.add_argument('--id', help='Page or database ID to scan', default=DEFAULT_DATABASE_ID)
    parser.add_argument('--workspace', help='Notion workspace URL for generating clickable links',
                       default="https://www.notion.so")
    parser.add_argument('--output', help='Report output filename base (without extension)')
    parser.add_argument('--api-key', help='Notion API key')
    parser.add_argument('--formats', help='Report formats to generate (json,csv,md,html)',
                      default="json,csv,html")
    args = parser.parse_args()
    
    # 优先级: 命令行参数 > 配置文件 > 环境变量
    notion_token = args.api_key or NOTION_API_KEY or os.environ.get("NOTION_API_KEY")
    
    if not notion_token:
        print("Error: No Notion API key provided. Please provide it through one of these methods:")
        print("1. Use --api-key parameter")
        print("2. Set NOTION_API_KEY variable in config.py")
        print("3. Set NOTION_API_KEY environment variable")
        return
        
    if not args.id:
        print("Error: No page or database ID specified. Use --id parameter")
        return
    

    try:
        detector = NotionImageDetector(notion_token, args.workspace)
        
        report = detector.scan_item(args.id)
        
        # 创建结果文件夹
        result_folder = create_result_folder()
        
        # 确定输出基本文件名
        base_filename = args.output
        if not base_filename:
            base_filename = "notion_image_report"
        
        # 生成完整路径
        base_path = os.path.join(result_folder, base_filename)
        
        # 生成报告
        formats = args.formats.lower().split(',')
        report_files = []
        
        if 'json' in formats:
            json_file = detector.save_report_json(f"{base_path}.json")
            report_files.append(json_file)
            
        if 'csv' in formats:
            csv_file = detector.save_report_csv(f"{base_path}.csv")
            report_files.append(csv_file)
            
        if 'md' in formats:
            md_file = detector.save_report_markdown(f"{base_path}.md")
            report_files.append(md_file)
            
        if 'html' in formats:
            html_file = detector.save_report_html(f"{base_path}.html")
            report_files.append(html_file)
        

        
        # 输出扫描摘要
        print(f"\nScan complete!")
        print(f"Found {len(report['external_images'])} external images")
        if report["database_scanned"]:
            print(f"Scanned {len(report['database_scanned'])} databases")
        print(f"\nReports generated:")
        for file in report_files:
            print(f"- {file}")
            
    except Exception as e:
        print(f"Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()