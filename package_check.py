def allowed(path):
    p=path.replace('\\','/').lower()
    return not any(k in p for k in ('pyside','pyqt','shiboken','qt6','qtvirtualkeyboard','qpdf.dll',
        'webbrowserinterop','win-arm64/','win-x86/','/x86/','polyfill.js','.jar','.pdb','vcruntime140','ucrtbase.dll','api-ms-win-'))

if __name__=='__main__':
    from PyInstaller.archive.readers import CArchiveReader
    archive=CArchiveReader('dist/HuntAccountManager-2.1.1.exe')
    names=list(archive.toc)+list(archive.open_embedded_archive('PYZ.pyz').toc)
    bad=[n for n in names if not allowed(n) and not n.endswith("polyfill.js")]
    if bad: raise SystemExit('Unexpected components: '+repr(bad))
    missing={'LICENSE','THIRD_PARTY_NOTICES.md','THIRD_PARTY_LICENSES.txt'}-set(names)
    if missing: raise SystemExit('Missing: '+repr(missing))
    print(len(names),'entries checked')
    for name in sorted(archive.toc):
        print(name)
