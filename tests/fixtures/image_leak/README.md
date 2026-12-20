# Image leak fixtures

`leaky.png` shows invented values in the shapes `scripts/check_image_leaks.py` rejects: an AWS-style
file system ID, a 12-digit number, a private IPv4 address, an e-mail address and a Cloud Shell
prompt. `clean.png` shows only documented placeholders and must produce no finding. None of the
values belongs to any real account. Both are 1100 px wide, black on white, rendered once with
Pillow's default font at 26 px; they are committed because rendering text needs Pillow, which this
repository does not depend on.
