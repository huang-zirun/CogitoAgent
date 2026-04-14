"""
主程序：自动化审稿系统
"""
import sys
import os
from module1_init import initialize_project
from module2_download import download_all_pdfs
from module3_extract_png import extract_all_pdfs_to_png
from module4_review import generate_reviews_for_all
from module5_docx_export import add_content_to_docx
from module_logger import get_workflow_logger
import utils


def main():
    """主函数"""
    print("=" * 60)
    print("自动化审稿系统")
    print("=" * 60)
    
    # 功能1：初始化项目
    print("\n【功能1】初始化项目结构...")
    result = initialize_project()
    if not result:
        print("初始化失败，程序退出")
        return
    
    date_str, links = result
    
    # 功能2：下载PDF文件
    print("\n【功能2】下载PDF文件...")
    manuscripts_data = download_all_pdfs(date_str, links)
    
    # 功能3：提取PNG图片
    print("\n【功能3】提取PDF第一页为PNG...")
    extract_all_pdfs_to_png(date_str)
    
    # 功能4：生成审稿意见
    print("\n【功能4】生成审稿意见...")
    generate_reviews_for_all(date_str)
    
    # 功能5：生成docx文件
    print("\n【功能5】生成docx文件...")
    add_content_to_docx(date_str)
    
    print("\n" + "=" * 60)
    print("所有功能执行完成！")
    print("=" * 60)
    
    # 提示日志位置
    log_dir = os.path.join(date_str, "logs")
    if os.path.exists(log_dir):
        print(f"\n日志文件已保存到：{log_dir}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n程序被用户中断")
        sys.exit(0)
    except Exception as e:
        print(f"\n\n程序执行出错：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
