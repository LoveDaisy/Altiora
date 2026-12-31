// Shared offline scene decoding and angular sampling. No network or DOM side effects.
export const VIEWS = {
  overview: { left: -4, right: 4, bottom: 5, top: 9 },
  detail: { left: -1, right: 1, bottom: 6, top: 8 },
};

export function decodeTerrain(buffer) {
  const v = new DataView(buffer);
  if (new TextDecoder().decode(new Uint8Array(buffer, 0, 4)) !== 'GGA1') throw Error('地形格式不符');
  const columns = v.getUint32(4, true), count = v.getUint32(8, true);
  const low = v.getFloat64(12, true), high = v.getFloat64(20, true), quantum = v.getFloat64(28, true);
  const start = 36 + (columns + 1) * 4;
  if (buffer.byteLength !== start + count * 6 || columns !== 1025 || low !== 2 || high !== 10 || quantum !== .002) throw Error('地形长度或角标度不符');
  const indices = new Uint32Array(columns + 1), tops = new Uint16Array(count), distances = new Uint16Array(count), lights = new Uint8Array(count), mass = new Uint8Array(count);
  for (let i = 0; i <= columns; i++) indices[i] = v.getUint32(36 + i * 4, true);
  if (indices[0] !== 0 || indices[columns] !== count) throw Error('地形索引不符');
  for (let i = 0; i < count; i++) {
    tops[i] = v.getUint16(start + i * 6, true); distances[i] = v.getUint16(start + i * 6 + 2, true);
    lights[i] = v.getUint8(start + i * 6 + 4); mass[i] = v.getUint8(start + i * 6 + 5);
  }
  for (let c = 0; c < columns; c++) {
    if (indices[c] > indices[c+1]) throw Error('地形索引倒序');
    let previous = 0;
    for (let j = indices[c]; j < indices[c+1]; j++) {
      if (tops[j] <= previous || tops[j] > 4000 || distances[j] < 1 || mass[j] > 1) throw Error('地形区间不符');
      previous = tops[j];
    }
  }
  return { columns, count, low, high, quantum, indices, tops, distances, lights, mass };
}

export function sampleTerrain(t, azimuthOffset, elevation) {
  if (azimuthOffset < -4 || azimuthOffset > 4 || elevation < t.low || elevation > t.high) return null;
  const c = Math.round((azimuthOffset + 4) / 8 * (t.columns - 1));
  let lo = t.indices[c], hi = t.indices[c+1];
  const bin = (elevation - t.low) / t.quantum;
  while (lo < hi) { const m = (lo + hi) >>> 1; if (t.tops[m] < bin) lo = m+1; else hi = m; }
  if (lo === t.indices[c+1]) return null;
  return { distance: t.distances[lo], light: t.lights[lo], mass: !!t.mass[lo] };
}

export function terrainColor(distance, light, mass) {
  const fog = Math.min(1, distance / 55000), shade = .48 + .65 * light / 255;
  const base = mass ? [187, 224, 235] : distance < 3000 ? [98, 113, 82] : [110, 132, 139];
  const haze = mass ? .18 : fog * .48;
  return base.map((n,i) => Math.round(n * shade * (1-haze) + [181,203,212][i] * haze));
}

export const signedOffset = n => n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '0';
export const distanceText = m => m < 1000 ? `${m.toFixed(0)} m` : `${(m/1000).toFixed(2)} km`;
export const stationName = n => n === 0 ? 'A · 0 m' : n === 300 ? 'B · +300 m' : `${signedOffset(n)} m`;
export function marginText(degrees) {
  return Math.abs(degrees) < 1 ? `${degrees >= 0 ? '+' : '−'}${(Math.abs(degrees)*60).toFixed(2)}′` : `${degrees >= 0 ? '+' : '−'}${Math.abs(degrees).toFixed(3)}°`;
}

// Surface silhouette and the adopted summit-height point answer different questions.
export function centreReading(station) {
  const [,foreground,surface] = station.contours[512];
  return { exposedMinutes:Math.max(0,(surface-foreground)*60), pointMargin:station.foreground_margin_deg };
}

// Include every drawn sample, the eye and the point-target ray in the vertical domain.
export function profileFrame(station) {
  const near=station.control_distance_m<1000, maxD=near?200:55000;
  const data=station.profile.filter(p=>p[0]<=maxD);
  const re=6371008.8/(1-.13), eye=station.ground_m+2,beta=station.summit_elevation_deg*Math.PI/180;
  const sight=d=>(re+eye)*Math.cos(beta)/Math.cos(d/re+beta)-re;
  const heights=[...data.map(p=>p[1]),eye,sight(0),sight(maxD),station.control_ground_m];
  const step=near?20:1000;
  const minZ=Math.floor((Math.min(...heights)-step*.25)/step)*step;
  const maxZ=Math.ceil((Math.max(...heights)+step*.25)/step)*step;
  return {near,maxD,data,minZ,maxZ,sight};
}
