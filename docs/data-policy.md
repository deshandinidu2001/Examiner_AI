# Data policy

`History/` and `Science/` contain local past papers, marking schemes, and textbooks. These materials may be copyrighted. Keep the folders read-only and out of Git. Read-only inventory may record filenames and metadata without copying document text into tracked files.

`data/` holds generated manifests, extracted text, and private evaluation inputs. Keep it local along with model weights and credentials. Track only synthetic or original fixtures and reports approved for publication. Store local credentials in `.env` and credentials for manual evaluation workflows in GitHub Actions secrets.

## Existing Git history

The repository initially tracked 22 PDFs. Commit 1 removes them from the index and ignores their folders. Earlier commits and existing clones still contain the PDFs. Keep the repository private until a history cleanup is explicitly authorized and completed if you intend to make it public.

## Before committing

Run `python scripts/check_repo_hygiene.py` with the intended changes staged. The check rejects tracked private dotenv files, files in the raw subject folders, and tracked files above 50,000,000 bytes. It reads Git's index and checks the working-tree sizes of tracked files. CI runs the same check on the checkout.
