import os
import subprocess
import sys
import math
import tempfile
from datetime import timedelta
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# Size limit for OpenAI API in bytes (20 MB - more conservative)
MAX_FILE_SIZE = 20 * 1024 * 1024

def get_file_path():
    file_path = input("Enter the full path to the video or audio file: ").strip()
    # Remove any surrounding quotes
    file_path = file_path.strip("\"'")
    return file_path

def is_valid_file(file_path):
    _, ext = os.path.splitext(file_path)
    return ext.lower() in ['.mp4', '.mp3']

def convert_video_to_audio(video_path):
    """Convert video to audio using ffmpeg with 64kbps bitrate and 16kHz sampling rate"""
    audio_path = video_path.rsplit('.', 1)[0] + '.mp3'
    print("Converting video to audio (64kbps, 16kHz)...")
    
    try:
        # Using ffmpeg with specific audio parameters
        result = subprocess.run([
            'ffmpeg', '-i', video_path, 
            '-ar', '16000',        # 16kHz sampling rate
            '-b:a', '64k',         # 64kbps bitrate
            '-ac', '1',            # Mono audio (helps reduce file size)
            audio_path
        ], capture_output=True, text=True, check=True)
        print("Conversion complete.")
        return audio_path
    except subprocess.CalledProcessError as e:
        print(f"Error during conversion: {e.stderr}")
        try:
            # Alternative method - try using Python's os.system
            print("Trying alternative conversion method...")
            command = f'ffmpeg -i "{video_path}" -ar 16000 -b:a 64k -ac 1 "{audio_path}"'
            os.system(command)
            print("Conversion complete.")
            return audio_path
        except Exception as e2:
            print(f"Error with alternative conversion: {e2}")
            sys.exit(1)
    except FileNotFoundError:
        print("Error: ffmpeg not found. Please install ffmpeg and make sure it's in your PATH.")
        print("You can download ffmpeg from: https://ffmpeg.org/download.html")
        sys.exit(1)

def get_audio_duration(audio_path):
    """Get the duration of an audio file in seconds using ffprobe"""
    try:
        result = subprocess.run([
            'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', audio_path
        ], capture_output=True, text=True, check=True)
        duration = float(result.stdout.strip())
        return duration
    except (subprocess.CalledProcessError, ValueError) as e:
        print(f"Error getting audio duration: {e}")
        return None

def get_audio_file_size(audio_path):
    """Get the file size in bytes"""
    return os.path.getsize(audio_path)

def split_audio(audio_path, chunk_duration):
    """Split audio file into chunks of specified duration in seconds"""
    print(f"Splitting audio into chunks of approximately {chunk_duration:.2f} seconds...")
    
    temp_dir = tempfile.mkdtemp()
    base_name = os.path.basename(audio_path).rsplit('.', 1)[0]
    chunk_files = []
    
    try:
        # Use ffmpeg to split the audio file
        duration = get_audio_duration(audio_path)
        if not duration:
            raise ValueError("Could not determine audio duration")
        
        num_chunks = math.ceil(duration / chunk_duration)
        print(f"Creating {num_chunks} chunks from {duration:.2f} seconds of audio...")
        
        for i in range(num_chunks):
            start_time = i * chunk_duration
            chunk_path = os.path.join(temp_dir, f"{base_name}_chunk_{i+1}.mp3")
            
            # Format the start time for ffmpeg (HH:MM:SS.ms)
            start_time_str = str(timedelta(seconds=start_time))
            
            # Create the command to extract a segment with specific audio parameters
            command = [
                'ffmpeg', '-y', '-i', audio_path, 
                '-ss', start_time_str, 
                '-t', str(chunk_duration),
                '-ar', '16000',        # 16kHz sampling rate
                '-b:a', '64k',         # 64kbps bitrate
                '-ac', '1',            # Mono audio
                '-c:a', 'libmp3lame',  # Use MP3 encoder explicitly
                chunk_path
            ]
            
            # Run the command
            subprocess.run(command, capture_output=True, check=True)
            chunk_files.append(chunk_path)
            
            # Check the actual size of the created chunk
            chunk_size = os.path.getsize(chunk_path)
            print(f"Created chunk {i+1}/{num_chunks}: {os.path.basename(chunk_path)} ({chunk_size / (1024 * 1024):.2f} MB)")
            
            # Verify chunk size doesn't exceed limit
            if chunk_size > MAX_FILE_SIZE:
                print(f"Warning: Chunk {i+1} exceeds size limit! Consider reducing chunk duration.")
    
    except Exception as e:
        print(f"Error splitting audio: {e}")
        # Clean up any chunks that were created
        for chunk in chunk_files:
            if os.path.exists(chunk):
                os.remove(chunk)
        sys.exit(1)
    
    return chunk_files

def transcribe_audio_chunk(chunk_path, client):
    """Transcribe a single audio chunk"""
    chunk_size = os.path.getsize(chunk_path)
    print(f"Transcribing chunk: {os.path.basename(chunk_path)} ({chunk_size / (1024 * 1024):.2f} MB)")
    
    # Double-check chunk size before sending
    if chunk_size > MAX_FILE_SIZE:
        print(f"Error: Chunk size ({chunk_size / (1024 * 1024):.2f} MB) exceeds limit. Skipping.")
        return ""
    
    try:
        with open(chunk_path, "rb") as audio_file:
            transcript = client.audio.transcriptions.create(
                model="whisper-1", 
                file=audio_file
            )
        return transcript.text
    except Exception as e:
        print(f"Error transcribing chunk {os.path.basename(chunk_path)}: {e}")
        return ""

def transcribe_audio(audio_path, client):
    """Transcribe audio, handling large files by chunking if necessary"""
    file_size = get_audio_file_size(audio_path)
    
    # If file is smaller than the limit, transcribe directly
    if file_size < MAX_FILE_SIZE:
        print(f"Transcribing audio in a single request ({file_size / (1024 * 1024):.2f} MB)...")
        try:
            with open(audio_path, "rb") as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1", 
                    file=audio_file
                )
            print("Transcription complete.")
            return transcript.text
        except Exception as e:
            print(f"Error during transcription: {e}")
            sys.exit(1)
    
    # For large files, split into chunks and transcribe each
    else:
        print(f"Audio file size ({file_size / (1024 * 1024):.2f} MB) exceeds the limit.")
        print("Breaking down into smaller chunks for processing...")
        
        # Calculate chunk duration based on file size
        duration = get_audio_duration(audio_path)
        if not duration:
            print("Could not determine audio duration. Exiting.")
            sys.exit(1)
        
        # Calculate bytes per second for the current file
        bytes_per_second = file_size / duration
        
        # For 64kbps @ 16kHz mono audio:
        # 64 kbps = 8 KB/s = 8192 bytes/second
        # Use this as our target bitrate for calculations
        target_bytes_per_second = 8192  # 64kbps
        
        # Calculate chunk duration to stay well under the limit
        # Using 18MB as target (leaving 2MB margin from our 20MB limit)
        target_chunk_size = 18 * 1024 * 1024
        chunk_duration = target_chunk_size / target_bytes_per_second
        
        # Ensure chunk duration is reasonable (not too short or too long)
        chunk_duration = max(60, min(chunk_duration, 1200))  # Between 1-20 minutes
        
        print(f"Using chunk duration of {chunk_duration:.2f} seconds (estimated {(chunk_duration * target_bytes_per_second) / (1024 * 1024):.2f} MB per chunk)")
        
        # Split the audio file
        chunk_files = split_audio(audio_path, chunk_duration)
        
        # Transcribe each chunk
        transcriptions = []
        for chunk_path in chunk_files:
            transcription = transcribe_audio_chunk(chunk_path, client)
            transcriptions.append(transcription)
            
            # Remove chunk after processing
            os.remove(chunk_path)
        
        # Combine all transcriptions
        full_transcription = " ".join(transcriptions)
        print("All chunks processed. Combined transcription complete.")
        
        # Clean up the temporary directory
        temp_dir = os.path.dirname(chunk_files[0]) if chunk_files else None
        if temp_dir and os.path.exists(temp_dir):
            try:
                os.rmdir(temp_dir)
            except OSError:
                # Directory might not be empty; that's okay
                pass
        
        return full_transcription

def save_transcription(text, original_path):
    output_path = original_path.rsplit('.', 1)[0] + '_transcribed.txt'
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f"Transcription saved to: {output_path}")
    except Exception as e:
        print(f"Error saving transcription: {e}")
        sys.exit(1)

def main():
    # Initialize the OpenAI client with the new API structure
    api_key = os.environ.get('OPENAI_API_KEY')
    if not api_key:
        print("Error: OPENAI_API_KEY not found. Set it in your .env file.")
        sys.exit(1)
    
    # Initialize the client
    client = OpenAI(api_key=api_key)

    file_path = get_file_path()

    if not os.path.exists(file_path):
        print(f"Error: File does not exist: {file_path}")
        return

    if not is_valid_file(file_path):
        print("Error: Invalid file type. Please use MP4 or MP3 files.")
        return

    print(f"Processing file: {file_path}")
    
    _, ext = os.path.splitext(file_path)
    if ext.lower() == '.mp4':
        audio_path = convert_video_to_audio(file_path)
    else:
        audio_path = file_path
        print("Audio file detected, skipping conversion.")

    transcription = transcribe_audio(audio_path, client)
    save_transcription(transcription, file_path)

    # Clean up temporary audio file if it was created
    if ext.lower() == '.mp4':
        try:
            os.remove(audio_path)
            print("Temporary audio file removed.")
        except Exception as e:
            print(f"Warning: Could not remove temporary audio file: {e}")

if __name__ == "__main__":
    main()