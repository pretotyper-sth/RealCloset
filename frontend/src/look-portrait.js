// 착장 요청 사본에만 적용한다. 프로필과 퍼스널 컬러 진단 사진은 유지한다.
export function portraitFrame(detections, width, height) {
  if (detections?.length !== 1) return null;
  const [a, b] = detections[0].keypoints || [];
  if (!a || !b) return null;
  const dx = Math.abs(b.x - a.x) * width;
  const dy = (b.y - a.y) * height * Math.sign(b.x - a.x);
  const distance = Math.hypot(dx, dy);
  const angle = Math.atan2(dy, dx);
  const x = (a.x + b.x) * width / 2, y = (a.y + b.y) * height / 2;
  if (!(distance >= 16 && dx > 0 && Math.abs(angle) < Math.PI / 4 &&
        x > 0 && x < width && y > 0 && y < height)) return null;
  if (Math.abs(angle) < .07 && distance >= Math.min(width, height) * .16) return null;
  // 눈 사이 거리를 기준으로 정수리와 턱 아래까지 포함한다.
  const size = Math.min(768, Math.round(distance * 4.6));
  return { x, y, angle, size, scale: size / (distance * 4.6) };
}

export async function lookPortrait(src, getDetector) {
  if (!src) return '';
  try {
    const photo = new Image();
    photo.crossOrigin = 'anonymous';
    photo.src = src;
    await photo.decode();
    const detector = await getDetector();
    const { naturalWidth: w, naturalHeight: h } = photo;
    const frame = portraitFrame(detector.detect(photo).detections, w, h);
    if (!frame) return src;
    const { x, y, angle, size, scale } = frame;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = Math.round(size * 440 / 416);
    const ctx = canvas.getContext('2d');
    ctx.imageSmoothingQuality = 'high';
    ctx.fillStyle = '#eee';
    ctx.fillRect(0, 0, size, canvas.height);
    ctx.translate(size / 2, canvas.height * .56);
    ctx.rotate(-angle);
    ctx.scale(scale, scale);
    ctx.drawImage(photo, -x, -y);
    return canvas.toDataURL('image/png');
  } catch {
    // 외부 아바타의 CORS 또는 감지 모듈 로딩 실패 시 기존 원본으로 생성한다.
    return src;
  }
}
