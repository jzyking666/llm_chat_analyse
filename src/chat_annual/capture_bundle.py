import io
import zipfile
from pathlib import Path


def extension_zip():
    result=io.BytesIO()
    root=Path(__file__).with_name('browser_extension')
    with zipfile.ZipFile(result,'w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.iterdir()):
            if path.is_file() and path.suffix in {'.json','.html','.js','.md'}:
                archive.writestr('chat-annual-capture/'+path.name,path.read_bytes())
    return result.getvalue()
