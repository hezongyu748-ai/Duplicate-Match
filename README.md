# Duplicate Match

Duplicate Match is a Windows desktop app for finding exact duplicate files by content.

It supports:
- Photos
- Videos
- PDF documents
- DOCX documents

## Features

- Scan one or two drives or folders at the same time
- Filter by file type
- Skip tiny files with a minimum size limit
- Group exact duplicates together
- Show image thumbnails
- Show video details
- Show document details
- Choose which file to keep
- Send selected files to the Recycle Bin

## How to run

1. Open `work/duplicate_finder/run_duplicate_finder.bat`
2. Choose Source A and optionally Source B
3. Select the file types you want to scan
4. Set the minimum file size if you want to skip tiny files
5. Start the scan

## How to use the results

- The left panel shows duplicate groups
- The middle panel lists files in the selected group
- The right panel shows preview and file information
- Use the keep option to mark the file you want to keep
- Use Delete Selected Item to send one selected file to the Recycle Bin
- Use Export HTML to save a report

## Safety

- The app does not permanently delete files
- Deletions go to the Recycle Bin
- It only matches exact content, not similar files

## Project layout

- `work/duplicate_finder` contains the app source code
- `work/duplicate_finder/tests` contains the tests
- `outputs/duplicate_finder` contains generated reports

