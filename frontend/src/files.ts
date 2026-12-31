import { IS_APP } from "./api";

/** 파일 저장. 웹은 내려받기, 앱은 잠시 임시 폴더에 두고 공유 창을 연 뒤 지운다(환자 파일이 휴대폰에 남지 않게). */
export async function saveFile(blob: Blob, name: string) {
  if (!IS_APP) {
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
    return;
  }
  const [{ Filesystem, Directory }, { Share }] = await Promise.all([import("@capacitor/filesystem"), import("@capacitor/share")]);
  const data = await new Promise<string>((ok, no) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(",", 2)[1]); r.onerror = () => no(r.error); r.readAsDataURL(blob);
  });
  const path = `share/${name}`;
  const { uri } = await Filesystem.writeFile({ path, data, directory: Directory.Cache, recursive: true });
  try { await Share.share({ files: [uri], dialogTitle: name }); }
  catch (e) { if (!/cancel/i.test(String(e))) throw e; }
  finally { setTimeout(() => void Filesystem.deleteFile({ path, directory: Directory.Cache }).catch(() => {}), 120_000); }
}

/** 지난번에 앱이 꺼져 지우지 못한 임시 파일을 정리한다. */
export async function clearSharedFiles() {
  if (!IS_APP) return;
  const { Filesystem, Directory } = await import("@capacitor/filesystem");
  await Filesystem.rmdir({ path: "share", directory: Directory.Cache, recursive: true }).catch(() => {});
}
