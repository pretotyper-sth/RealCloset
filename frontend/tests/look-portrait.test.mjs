import test from 'node:test';
import assert from 'node:assert/strict';
import { portraitFrame } from '../src/look-portrait.js';

test('portrait frame levels either tilt using pixel coordinates without stretching the face', () => {
  for (const direction of [1, -1]) {
    const points = [{x:.4,y:.5}, {x:.5,y:.5+direction*.14}];
    const frame = portraitFrame([{keypoints:points}], 800, 400);
    assert.equal(frame.x, 360);
    assert.ok(Math.abs(frame.angle - direction * Math.atan2(56, 80)) < 1e-6);
    assert.deepEqual(portraitFrame([{keypoints:points.reverse()}], 800, 400), frame);
    assert.ok(Math.abs(frame.scale - 1) < .01);
  }
});
test('ambiguous, too small or already framed photos are left alone', () => {
  const face = {keypoints:[{x:.4,y:.5},{x:.6,y:.5}]};
  for (const detections of [[], [{}], [face, face], [face]]) {
    assert.equal(portraitFrame(detections, 512, 512), null);
  }
  assert.equal(portraitFrame([face], 48, 48), null);
});
