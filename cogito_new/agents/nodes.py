"""
LangGraph node functions for the paper processing workflow
Each node wraps a service and updates PaperState
NOW WITH: Concurrency control, retry logic, and progress tracking
"""
import os
from pathlib import Path
from typing import Dict, Any
import asyncio

from core.state import PaperState
from services import DownloadService, OCRService, LLMService
from core.concurrency import concurrency_manager
from core.progress import progress_tracker


async def download_node(state: PaperState) -> Dict[str, Any]:
    """
    Download PDF from URL using DownloadService with concurrency control

    Updates state with: file_path, file_md5, file_size, status, error_log
    """
    url = state['url']
    date_str = state['date_str']
    paper_id = state['paper_id']

    # Update progress
    progress_tracker.update_step(paper_id, 'downloading')

    # Create destination directory
    dest_dir = date_str
    Path(dest_dir).mkdir(parents=True, exist_ok=True)

    # Update status
    updates = {
        'status': 'downloading'
    }

    try:
        # Acquire download semaphore
        async with concurrency_manager.acquire_download():
            # Initialize download service
            service = DownloadService()

            # Download with retry (run in thread pool since it's sync)
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                service.download_with_retry,
                url,
                dest_dir
            )

            if result['success']:
                updates.update({
                    'status': 'downloaded',
                    'file_path': result['file_path'],
                    'file_md5': result['md5'],
                    'file_size': result['size_bytes']
                })
                progress_tracker.update_step(paper_id, 'downloaded')
            else:
                # Download failed after retries
                error_msg = f"Download failed: {result['error']}"
                updates.update({
                    'status': 'failed',
                    'error_log': state.get('error_log', []) + [error_msg]
                })

    except Exception as e:
        error_msg = f"Download node exception: {str(e)}"
        updates.update({
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        })

    return updates


async def convert_node(state: PaperState) -> Dict[str, Any]:
    """
    Convert PDF first page to PNG image

    Updates state with: image_path, status, error_log
    """
    from pdf2image import convert_from_path

    file_path = state.get('file_path')
    date_str = state['date_str']
    paper_id = state['paper_id']

    progress_tracker.update_step(paper_id, 'converting')

    updates = {
        'status': 'converting'
    }

    if not file_path or not os.path.exists(file_path):
        error_msg = "Cannot convert: PDF file not found"
        return {
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        }

    try:
        # Run in thread pool since pdf2image is sync
        loop = asyncio.get_running_loop()
        images = await loop.run_in_executor(
            None,
            convert_from_path,
            file_path,
            200,  # dpi
            None,  # output_folder
            1,     # first_page
            1,     # last_page
        )

        if images:
            # Save as PNG
            base_name = os.path.splitext(os.path.basename(file_path))[0]
            png_filename = f"{base_name}.png"
            png_path = os.path.join(date_str, png_filename)

            await loop.run_in_executor(None, images[0].save, png_path, 'PNG')

            updates.update({
                'status': 'converted',
                'image_path': png_path
            })
            progress_tracker.update_step(paper_id, 'converted')
        else:
            error_msg = "No images extracted from PDF"
            updates.update({
                'status': 'failed',
                'error_log': state.get('error_log', []) + [error_msg]
            })

    except Exception as e:
        error_msg = f"Conversion failed: {str(e)}"
        updates.update({
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        })

    return updates


async def ocr_node(state: PaperState) -> Dict[str, Any]:
    """
    Extract text from PDF using OCR with concurrency control and retry

    Updates state with: ocr_content, ocr_pages, ocr_duration, status, error_log
    """
    file_path = state.get('file_path')
    paper_id = state['paper_id']

    progress_tracker.update_step(paper_id, 'extracting_text')

    updates = {
        'status': 'extracting_text'
    }

    if not file_path or not os.path.exists(file_path):
        error_msg = "Cannot extract text: PDF file not found"
        return {
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        }

    try:
        # Acquire OCR semaphore with rate limiting
        async with concurrency_manager.acquire_ocr():
            service = OCRService()

            # Use async version with retry
            result = await service.extract_text_async(file_path, truncate_refs=True)

            if result['success']:
                updates.update({
                    'status': 'text_extracted',
                    'ocr_content': result['content'],
                    'ocr_pages': result['pages'],
                    'ocr_duration': result['duration']
                })
                progress_tracker.update_step(paper_id, 'text_extracted')
            else:
                error_msg = f"OCR failed: {result['error']}"
                updates.update({
                    'status': 'failed',
                    'error_log': state.get('error_log', []) + [error_msg]
                })

    except Exception as e:
        error_msg = f"OCR node exception: {str(e)}"
        updates.update({
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        })

    return updates


async def review_node(state: PaperState) -> Dict[str, Any]:
    """
    Generate AI review from OCR content with concurrency control and retry

    Updates state with: review_content, llm_tokens, llm_model, status, error_log
    """
    ocr_content = state.get('ocr_content')
    paper_id = state['paper_id']

    progress_tracker.update_step(paper_id, 'reviewing')

    updates = {
        'status': 'reviewing'
    }

    if not ocr_content:
        error_msg = "Cannot review: No OCR content available"
        return {
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        }

    try:
        # Acquire LLM semaphore with rate limiting
        async with concurrency_manager.acquire_llm():
            service = LLMService()

            # Use async version with retry
            result = await service.generate_review_async(ocr_content)

            if result['success']:
                updates.update({
                    'status': 'completed',
                    'review_content': result['review'],
                    'llm_tokens': result['tokens'],
                    'llm_model': result['model']
                })
                progress_tracker.update_step(paper_id, 'completed')
            else:
                error_msg = f"Review generation failed: {result['error']}"
                updates.update({
                    'status': 'failed',
                    'error_log': state.get('error_log', []) + [error_msg]
                })

    except Exception as e:
        error_msg = f"Review node exception: {str(e)}"
        updates.update({
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        })

    return updates


async def save_node(state: PaperState) -> Dict[str, Any]:
    """
    Save paper state to manuscripts.json (thread-safe)

    This node persists the current state to disk, including status and error_log
    so that failures are fully recorded.
    """
    import json
    from filelock import FileLock

    date_str = state['date_str']
    url = state['url']
    paper_id = state['paper_id']

    progress_tracker.update_step(paper_id, 'saving')

    json_path = os.path.join(date_str, 'manuscripts.json')
    lock_path = json_path + '.lock'

    try:
        # Thread-safe JSON update
        loop = asyncio.get_running_loop()

        def _save():
            with FileLock(lock_path, timeout=10):
                # Load existing data
                if os.path.exists(json_path):
                    with open(json_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                else:
                    data = {'links': [], 'files': {}}

                # Add URL to links if not present
                if url not in data['links']:
                    data['links'].append(url)

                # Update file info
                if url not in data['files']:
                    data['files'][url] = {}

                file_info = data['files'][url]

                # Update with current state
                if state.get('file_path'):
                    file_info['filename'] = os.path.basename(state['file_path'])
                if state.get('file_md5'):
                    file_info['md5'] = state['file_md5']
                if state.get('image_path'):
                    file_info['png_filename'] = os.path.basename(state['image_path'])
                if state.get('review_content'):
                    file_info['review'] = state['review_content']

                # Always persist status and error_log for full failure visibility
                file_info['status'] = state.get('status', 'unknown')
                if state.get('error_log'):
                    file_info['error_log'] = state['error_log']

                # Save back to disk
                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)

        await loop.run_in_executor(None, _save)

        return {'status': state.get('status', 'completed')}

    except Exception as e:
        error_msg = f"Save failed: {str(e)}"
        return {
            'status': 'failed',
            'error_log': state.get('error_log', []) + [error_msg]
        }


# Conditional routing functions

def should_retry_download(state: PaperState) -> str:
    """Decide if download should be retried"""
    if state['status'] == 'downloaded':
        return 'convert'

    retry_count = state.get('retry_count', 0)
    max_retries = 3

    if retry_count < max_retries:
        return 'retry_download'
    else:
        return 'failed'


def route_after_download(state: PaperState) -> str:
    """Route after download completes"""
    if state['status'] == 'downloaded':
        return 'convert'
    else:
        return 'save'  # Save failed state


def route_after_convert(state: PaperState) -> str:
    """Route after image conversion"""
    if state['status'] == 'converted':
        return 'ocr'
    else:
        return 'save'


def route_after_ocr(state: PaperState) -> str:
    """Route after OCR extraction"""
    if state['status'] == 'text_extracted':
        return 'review'
    else:
        return 'save'


def route_after_review(state: PaperState) -> str:
    """Route after review generation"""
    # Always save after review (success or fail)
    return 'save'
