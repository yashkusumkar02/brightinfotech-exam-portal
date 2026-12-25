/**
 * Browser-side privacy-preserving webcam proctoring utilities.
 * Runs 100% locally in the browser on <video> frames via an offscreen <canvas>.
 * NEVER requests microphone/audio unless explicitly enabled on an exam.
 */

export type LightingStatus = 'ok' | 'low_light' | 'dark' | 'overexposed' | 'pending';
export type FaceStatus = 'single_face' | 'no_face' | 'multiple_faces' | 'off_center' | 'pending';

export interface FaceBoxNormalized {
  x: number;
  y: number;
  width: number;
  height: number;
  frameWidth: number;
  frameHeight: number;
}

export interface CameraFramingTransform {
  scale: number;
  translateXPercent: number;
  translateYPercent: number;
}

export interface FrameProctoringResult {
  frameReady: boolean;
  meanLuminance: number;
  contrastStdDev: number;
  obstructed: boolean;
  sceneChanged?: boolean;
  sceneDelta?: number;
  lightingStatus: LightingStatus;
  faceStatus: FaceStatus;
  faceCount: number;
  faceOffCenter?: boolean;
  faceBox?: FaceBoxNormalized;
  framingTransform?: CameraFramingTransform;
  confidenceScore?: number;
  detectorMode: 'FaceDetector' | 'canvas_heuristic';
  message: string;
}

declare global {
  interface Window {
    FaceDetector?: new (opts?: { fastMode?: boolean; maxDetectedFaces?: number }) => {
      detect: (source: CanvasImageSource) => Promise<Array<{ boundingBox: DOMRectReadOnly }>>;
    };
  }
}

let cachedCanvas: HTMLCanvasElement | null = null;
let cachedDetector: InstanceType<NonNullable<Window['FaceDetector']>> | null = null;
let previousSampleGrid: number[] | null = null;

export function resetProctoringBaseline(): void {
  previousSampleGrid = null;
}

export function captureEvidenceDataUrl(video: HTMLVideoElement | null): string | null {
  if (!video || video.readyState < 2 || video.videoWidth <= 0 || video.videoHeight <= 0) return null;
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas');
  c.width = 320;
  c.height = 240;
  const ctx = c.getContext('2d');
  if (!ctx) return null;
  ctx.drawImage(video, 0, 0, c.width, c.height);
  try {
    return c.toDataURL('image/jpeg', 0.55);
  } catch {
    return null;
  }
}

function getOffscreenCanvas(w = 96, h = 72): HTMLCanvasElement | null {
  if (typeof document === 'undefined') return null;
  if (!cachedCanvas) {
    cachedCanvas = document.createElement('canvas');
  }
  cachedCanvas.width = w;
  cachedCanvas.height = h;
  return cachedCanvas;
}

export async function analyzeVideoFrame(video: HTMLVideoElement | null): Promise<FrameProctoringResult> {
  if (!video || video.readyState < 2 || video.videoWidth <= 0 || video.videoHeight <= 0) {
    return {
      frameReady: false,
      meanLuminance: 0,
      contrastStdDev: 0,
      obstructed: false,
      lightingStatus: 'pending',
      faceStatus: 'pending',
      faceCount: 0,
      detectorMode: 'canvas_heuristic',
      message: 'Waiting for camera video frames...',
    };
  }

  const canvas = getOffscreenCanvas(96, 72);
  const ctx = canvas?.getContext('2d', { willReadFrequently: true });
  if (!canvas || !ctx) {
    return {
      frameReady: false,
      meanLuminance: 120,
      contrastStdDev: 25,
      obstructed: false,
      lightingStatus: 'ok',
      faceStatus: 'single_face',
      faceCount: 1,
      detectorMode: 'canvas_heuristic',
      message: 'Camera active.',
    };
  }

  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
  const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const data = img.data;
  const totalPixels = canvas.width * canvas.height;

  let sum = 0;
  let sumSq = 0;
  let darkPixels = 0;
  let brightPixels = 0;

  // Analyze center ROI variance to help detect covered lens vs active subject when FaceDetector isn't present
  let centerSum = 0;
  let centerSumSq = 0;
  let centerCount = 0;

  for (let y = 0; y < canvas.height; y++) {
    for (let x = 0; x < canvas.width; x++) {
      const idx = (y * canvas.width + x) * 4;
      const lum = 0.2126 * data[idx] + 0.7152 * data[idx + 1] + 0.0722 * data[idx + 2];
      sum += lum;
      sumSq += lum * lum;
      if (lum < 25) darkPixels++;
      if (lum > 240) brightPixels++;

      if (x >= 24 && x <= 72 && y >= 12 && y <= 60) {
        centerSum += lum;
        centerSumSq += lum * lum;
        centerCount++;
      }
    }
  }

  const mean = sum / totalPixels;
  const variance = Math.max(0, sumSq / totalPixels - mean * mean);
  const stdDev = Math.sqrt(variance);
  const darkRatio = darkPixels / totalPixels;
  const brightRatio = brightPixels / totalPixels;

  const centerMean = centerCount ? centerSum / centerCount : mean;
  const centerStdDev = centerCount ? Math.sqrt(Math.max(0, centerSumSq / centerCount - centerMean * centerMean)) : stdDev;

  // Compact 12x9 coarse luminance grid for local abrupt scene-change detection
  const grid: number[] = [];
  for (let gy = 0; gy < 9; gy++) {
    for (let gx = 0; gx < 12; gx++) {
      const px = Math.min(canvas.width - 1, gx * 8 + 4);
      const py = Math.min(canvas.height - 1, gy * 8 + 4);
      const pidx = (py * canvas.width + px) * 4;
      grid.push(0.2126 * data[pidx] + 0.7152 * data[pidx + 1] + 0.0722 * data[pidx + 2]);
    }
  }
  let sceneDelta = 0;
  let sceneChanged = false;
  if (previousSampleGrid && previousSampleGrid.length === grid.length) {
    let diffSum = 0;
    for (let i = 0; i < grid.length; i++) {
      diffSum += Math.abs(grid[i] - previousSampleGrid[i]);
    }
    sceneDelta = Math.round((diffSum / grid.length) * 10) / 10;
    sceneChanged = sceneDelta >= 38;
  }
  previousSampleGrid = grid;

  const obstructed = stdDev < 6.5 && (mean < 28 || darkRatio > 0.9);

  let lightingStatus: LightingStatus = 'ok';
  if (mean < 32 || darkRatio > 0.85) {
    lightingStatus = 'dark';
  } else if (mean < 55) {
    lightingStatus = 'low_light';
  } else if (mean > 228 || brightRatio > 0.85) {
    lightingStatus = 'overexposed';
  }

  let faceCount = 1;
  let faceStatus: FaceStatus = 'single_face';
  let faceOffCenter = false;
  let detectorMode: 'FaceDetector' | 'canvas_heuristic' = 'canvas_heuristic';
  let faceBox: FaceBoxNormalized | undefined;
  let framingTransform: CameraFramingTransform = { scale: 1.05, translateXPercent: 0, translateYPercent: 0 };
  let confidenceScore = 0.85;

  if (obstructed || lightingStatus === 'dark') {
    faceCount = 0;
    faceStatus = 'no_face';
    confidenceScore = 0.92;
  } else if (typeof window !== 'undefined' && typeof window.FaceDetector === 'function') {
    detectorMode = 'FaceDetector';
    try {
      if (!cachedDetector) {
        cachedDetector = new window.FaceDetector({ fastMode: true, maxDetectedFaces: 4 });
      }
      const faces = await cachedDetector.detect(canvas);
      faceCount = faces.length;
      if (faceCount === 0) {
        faceStatus = 'no_face';
        confidenceScore = 0.88;
      } else if (faceCount === 1) {
        const box = faces[0].boundingBox;
        if (box && box.width > 0 && box.height > 0) {
          faceBox = {
            x: box.x,
            y: box.y,
            width: box.width,
            height: box.height,
            frameWidth: canvas.width,
            frameHeight: canvas.height,
          };
          const cx = (box.x + box.width / 2) / canvas.width;
          const cy = (box.y + box.height / 2) / canvas.height;
          const faceRatioH = box.height / canvas.height;
          // Target smooth head-and-shoulders framing: center X=0.50, center Y=0.42, face height ~0.42 of preview
          const idealScale = Math.min(1.42, Math.max(1.04, 0.40 / Math.max(0.18, faceRatioH)));
          const tx = Math.max(-14, Math.min(14, (0.5 - cx) * 45));
          const ty = Math.max(-14, Math.min(14, (0.42 - cy) * 45));
          framingTransform = {
            scale: Math.round(idealScale * 100) / 100,
            translateXPercent: Math.round(tx * 10) / 10,
            translateYPercent: Math.round(ty * 10) / 10,
          };
          confidenceScore = 0.94;
          if (cx < 0.14 || cx > 0.86 || cy < 0.12 || cy > 0.88) {
            faceOffCenter = true;
            faceStatus = 'off_center';
            confidenceScore = 0.78;
          } else {
            faceStatus = 'single_face';
          }
        } else {
          faceStatus = 'single_face';
        }
      } else {
        faceStatus = 'multiple_faces';
        confidenceScore = 0.93;
      }
    } catch {
      detectorMode = 'canvas_heuristic';
      faceCount = centerStdDev >= 8 ? 1 : 0;
      faceStatus = faceCount === 1 ? 'single_face' : 'no_face';
      confidenceScore = 0.65;
    }
  } else {
    // Fallback heuristic when Shape Detection API is unavailable: flat frame (<7.5 stdDev) = no visible subject
    faceCount = centerStdDev >= 7.5 ? 1 : 0;
    faceStatus = faceCount === 1 ? 'single_face' : 'no_face';
    confidenceScore = 0.62;
  }

  let message = 'Lighting & camera presence verified.';
  if (obstructed) {
    message = 'Camera appears covered or obstructed. Uncover your camera to continue.';
  } else if (lightingStatus === 'dark') {
    message = 'Your camera lighting is too dark. Please move to a well-lit area before continuing.';
  } else if (lightingStatus === 'overexposed') {
    message = 'Camera image is heavily overexposed/glaring. Reduce direct backlight.';
  } else if (faceStatus === 'multiple_faces') {
    message = 'Multiple faces detected in camera frame. Only the examinee may be present.';
  } else if (faceStatus === 'off_center') {
    message = 'Your face is positioned near the edge of the frame. Please center yourself in view.';
  } else if (faceStatus === 'no_face') {
    message = 'Your face is not clearly visible in the frame. Center yourself in front of the webcam.';
  } else if (lightingStatus === 'low_light') {
    message = 'Lighting is slightly dim — consider brightening your room for uninterrupted proctoring.';
  }

  return {
    frameReady: true,
    meanLuminance: Math.round(mean),
    contrastStdDev: Math.round(stdDev * 10) / 10,
    obstructed,
    sceneChanged,
    sceneDelta,
    lightingStatus,
    faceStatus,
    faceCount,
    faceOffCenter,
    faceBox,
    framingTransform,
    confidenceScore,
    detectorMode,
    message,
  };
}
