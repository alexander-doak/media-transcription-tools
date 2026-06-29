#!/usr/bin/env python3
"""
PPTX to Markdown Converter using Anthropic's Vision API
Extracts all text content from PowerPoint files including text from images
"""

import os
import sys
import base64
from pathlib import Path
from dotenv import load_dotenv
from pptx import Presentation
import anthropic
from typing import Optional

load_dotenv()

ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY')

def clean_file_path(file_path):
    """Remove surrounding quotes from file path if present"""
    file_path = file_path.strip()
    if (file_path.startswith('"') and file_path.endswith('"')) or \
       (file_path.startswith("'") and file_path.endswith("'")):
        file_path = file_path[1:-1]
    return file_path

def detect_image_media_type(image_bytes):
    """Detect the media type of an image from its bytes"""
    # Check magic bytes at the beginning of the file
    if image_bytes[:8] == b'\x89PNG\r\n\x1a\n':
        return "image/png"
    elif image_bytes[:3] == b'\xff\xd8\xff':
        return "image/jpeg"
    elif image_bytes[:6] in (b'GIF87a', b'GIF89a'):
        return "image/gif"
    elif image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP':
        return "image/webp"
    else:
        # Default to JPEG if unknown
        return "image/jpeg"

def extract_text_from_image_anthropic(image_bytes) -> Optional[str]:
    """Extract text from image using Anthropic's Vision API"""
    try:
        # Initialize Anthropic client
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        
        # Convert image bytes to base64
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        
        # Detect media type from image bytes
        media_type = detect_image_media_type(image_bytes)
        
        # Create the message with the image
        message = client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=1024,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Please extract and transcribe ALL text you can see in this image. Include text from all regions, columns, boxes, or sections. Format the output clearly, preserving the structure where possible. If there are multiple distinct sections or columns, clearly separate them. Only return the extracted text, no additional commentary."
                        },
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64_image
                            }
                        }
                    ]
                }
            ]
        )
        
        # Extract the text from the response
        extracted_text = message.content[0].text
        return extracted_text.strip() if extracted_text else None
        
    except Exception as e:
        print(f"Warning: Could not extract text from image using Anthropic API: {e}")
        return None

def extract_text_from_shape(shape, shape_num=None, slide_num=None):
    """Extract text from a shape, including text frames and images"""
    text_parts = []
    
    # Extract text from text frame if present
    if hasattr(shape, "text_frame") and shape.text_frame:
        text = shape.text_frame.text.strip()
        if text:
            text_parts.append(text)
    
    # Extract text from table if present
    if hasattr(shape, "has_table") and shape.has_table:
        try:
            table_text = []
            for row in shape.table.rows:
                row_text = []
                for cell in row.cells:
                    cell_text = cell.text.strip()
                    if cell_text:
                        row_text.append(cell_text)
                if row_text:
                    table_text.append(" | ".join(row_text))
            if table_text:
                text_parts.append("\n".join(table_text))
        except Exception as e:
            print(f"Warning: Could not process table: {e}")
    
    # Extract text from images using Anthropic Vision API
    if hasattr(shape, "shape_type") and shape.shape_type == 13:  # Picture type
        try:
            if shape_num and slide_num:
                print(f"  Processing image on slide {slide_num}, shape {shape_num} with Anthropic Vision API...")
            
            image_bytes = shape.image.blob
            extracted_text = extract_text_from_image_anthropic(image_bytes)
            
            if extracted_text:
                text_parts.append(f"\n[Image content]:\n{extracted_text}")
                if shape_num and slide_num:
                    print(f"    Successfully extracted text from image")
            else:
                if shape_num and slide_num:
                    print(f"    No text found in image")
                    
        except Exception as e:
            print(f"Warning: Could not process image in shape: {e}")
    
    return "\n".join(text_parts)

def pptx_to_markdown(pptx_path, verbose=False):
    """Convert PPTX file to Markdown format"""
    try:
        # Load the presentation
        if verbose:
            print("\nLoading presentation...")
        prs = Presentation(pptx_path)
        if verbose:
            print(f"Loaded presentation with {len(prs.slides)} slides")
        
        markdown_content = []
        
        # Add title
        markdown_content.append(f"# {Path(pptx_path).stem}\n")
        
        # Process each slide
        for slide_num, slide in enumerate(prs.slides, start=1):
            if verbose:
                print(f"\nProcessing slide {slide_num}")
            
            slide_content = []
            
            # Add slide header
            slide_content.append(f"\n## Slide {slide_num}\n")
            
            # Extract text from all shapes in the slide
            for shape_num, shape in enumerate(slide.shapes, start=1):
                if verbose:
                    text = extract_text_from_shape(shape, shape_num, slide_num)
                else:
                    text = extract_text_from_shape(shape)
                    
                if text:
                    slide_content.append(text)
                
                # Process grouped shapes
                if hasattr(shape, "shapes"):
                    if verbose:
                        print(f"  Shape {shape_num} has grouped shapes")
                    for sub_num, sub_shape in enumerate(shape.shapes, start=1):
                        if verbose:
                            sub_text = extract_text_from_shape(sub_shape, f"{shape_num}.{sub_num}", slide_num)
                        else:
                            sub_text = extract_text_from_shape(sub_shape)
                        if sub_text:
                            slide_content.append(sub_text)
            
            # Add slide content if any text was found
            if len(slide_content) > 1:  # More than just the slide header
                markdown_content.extend(slide_content)
            else:
                markdown_content.append("*[No text content found on this slide]*")
        
        return "\n\n".join(markdown_content)
    
    except Exception as e:
        raise Exception(f"Error processing PPTX file: {e}")

def main():
    # Get input file path from user
    print("PPTX to Markdown Converter - Using Anthropic Vision API")
    print("-" * 55)
    
    # Check for verbose flag
    verbose = "--verbose" in sys.argv or "-v" in sys.argv

    if not ANTHROPIC_API_KEY:
        print("Error: ANTHROPIC_API_KEY not found. Set it in your .env file.")
        sys.exit(1)
    
    file_path = input("Enter the full path to your PPTX file: ")
    file_path = clean_file_path(file_path)
    
    # Convert to Path object for cross-platform compatibility
    input_path = Path(file_path)
    
    # Validate input file
    if not input_path.exists():
        print(f"Error: File not found: {input_path}")
        sys.exit(1)
    
    if not input_path.suffix.lower() == '.pptx':
        print("Error: File must have .pptx extension")
        sys.exit(1)
    
    # Create output file path
    output_path = input_path.with_suffix('.md')
    
    print(f"\nProcessing: {input_path}")
    print(f"Output will be saved to: {output_path}")
    if not verbose:
        print("(Run with --verbose or -v flag for detailed progress)")
    
    try:
        # Convert PPTX to Markdown
        markdown_content = pptx_to_markdown(str(input_path), verbose=verbose)
        
        # Save to file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(markdown_content)
        
        print(f"\nSuccess! Markdown file saved to: {output_path}")
        print(f"File size: {len(markdown_content)} characters")
        
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    # Check for required dependencies
    try:
        import pptx
        import anthropic
    except ImportError as e:
        print("Missing required dependency!")
        print("Please install the required packages:")
        print("  pip install python-pptx anthropic")
        sys.exit(1)
    
    main()