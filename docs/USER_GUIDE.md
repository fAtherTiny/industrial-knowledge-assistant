# User-Friendly Features Guide

## 🚀 Getting Started

IKA has been designed with an intuitive, modern interface. Here's what you can do:

### Set Up a Workspace
1. On first run from localhost, create the workspace and owner account on the setup page
2. Set a strong password of at least 12 characters
3. Owners can invite teammates from **Workspace** settings; invite links expire after seven days
4. Choose **Reviewer** for people who can approve/reject revisions, or **Member** for people who upload revisions and ask questions

### Upload Documents
1. **Drag & Drop** - Simply drag PDF, DOCX, TXT, Markdown, or CSV files directly onto the upload area
2. **File Picker** - Click "Choose a document" and browse your computer
3. **Progress Indicator** - See real-time upload progress with a visual bar
4. New documents are indexed as pending and must be approved by an owner or reviewer before they are used for answers

### Search & Navigate
- **Document Search** - Search your library by filename and combine it with the status filter (indexed, empty, failed, queued, or processing)
- **Library Management** - Delete a document from its library row or detail page; deletion removes the original file and its indexed passages after confirmation
- **Revision history** - Upload replacement files as new revisions; approve a revision to make it current, while preserving older approved versions
- **Result Feedback** - See how many documents match the current filters, with a clear message when none match
- **Fast Navigation** - Click any document to open it and browse pages with keyboard or on-screen controls
- **Page Reader** - In-workspace PDF viewer with:
  - Page navigation (previous/next buttons)
  - Page number input for jumping to specific pages
  - Zoom in/out controls
  - Fit-to-width mode for optimal reading
  - Page counter showing current position

### Ask Questions
1. Navigate to **"Ask assistant"** tab
2. Type your question in the text area (examples are shown in the sidebar)
3. **Keyboard Shortcut**: Press `Ctrl+Enter` (or `Cmd+Enter` on Mac) to submit
4. **Workspace-scoped**: Answers only use current, approved documents in the active workspace
5. **Evidence-Based**: Each answer includes links to source documents and exact pages
6. **Usage limits**: Workspace settings shows the monthly question usage and document cap

### View Answer Details
- Answers are built from the most relevant passages in your documents
- **Sources section** shows clickable links to each source document
- Click any source to open the document and see the cited page

### Conversation History
- Workspace questions are saved and accessible in the "Recent questions" section
- Click any previous question to view the full conversation again

### Workspace Usage
- The current MVP enforces the workspace's monthly question allowance and document-family cap
- No payment collection or automatic plan upgrade is active
- The first owner can share workspace access using expiring invite links; share links only with the intended teammate

## 🎯 Pro Tips

### Maximum Efficiency
- **Quick Actions**: Use `Ctrl+Enter` to submit questions without clicking the button
- **Direct Navigation**: Citation links in answers take you directly to the relevant page in the source document
- **Library Management**: Delete or re-index documents to keep your library organized
- **Delete carefully**: Deletion is permanent and removes the stored original plus its search index; confirm the prompt before proceeding

### Best Practices
- **Clear Questions**: Ask specific questions for better results
- **Context**: Include relevant keywords from your documents
- **Volume**: The more indexed content you have, the better the retrieval quality

### Advanced Usage
- Set `ANSWER_PROVIDER=openai` in `.env` for AI-powered synthesis (requires API key)
- Use `MAX_UPLOAD_MB` to control file size limits
- Configure `PORT` to run on a different network port

## 📋 Supported File Types

| Format | Support | Notes |
|--------|---------|-------|
| **PDF** | ✓ Full | In-workspace reader with page navigation |
| **DOCX** | ✓ Extract | Downloaded as-is (layout not rendered in-app) |
| **TXT** | ✓ Full | Plain text, displayed in preview |
| **Markdown** | ✓ Full | Preserves structure and formatting |
| **CSV** | ✓ Full | Rows indexed as passages |

## 🔒 Privacy & Security

- **Workspace isolation**: Signed-in users can access only workspaces they belong to
- **Local mode**: The default extractive answer mode runs without sending document excerpts to an AI provider
- **Hosted AI**: If OpenAI mode is enabled, the question and retrieved excerpts are sent to that provider
- **CSRF Protection**: Browser forms are protected against cross-site attacks
- **Secure Storage**: Files are stored with safe, random names
- **SQLite Local Database**: Your index stays with you

## 💡 Troubleshooting

**Question:** No results for my question?
- Check that your documents are "indexed" (not "failed" or "empty")
- Try simpler keywords
- Ensure your questions are relevant to your indexed documents

**Question:** Upload failed?
- Check file size (default limit is 20 MB)
- Verify file format is supported
- Ensure file is not corrupted

**Question:** Can't find a document?
- Use the search box to filter your library
- Check if the document is marked as "indexed" and not "failed"

## 🎨 Customization

Edit your `.env` file to customize:

```bash
# Change the port number
PORT=5003

# Configure upload file size limit (MB)
MAX_UPLOAD_MB=50

# Enable OpenAI-powered answers (requires API key)
ANSWER_PROVIDER=openai
OPENAI_API_KEY=your-key-here
OPENAI_MODEL=gpt-4o-mini

# Change session security
COOKIE_SECURE=0
```

## 🔧 Getting Help

For technical issues, check:
- Application logs in the console output
- `/health` endpoint returns service status
- Database consistency with `flask --app run.py db current`
