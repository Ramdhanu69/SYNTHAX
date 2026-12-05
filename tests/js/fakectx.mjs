// A fake CanvasRenderingContext2D that records method calls and property writes.
export function fakeContext() {
  const calls = [];
  const props = {};
  const target = {
    calls,
    props,
    measureText: (text) => ({ width: 6 * String(text).length }),
    createLinearGradient: (...args) => {
      const stops = [];
      calls.push(["createLinearGradient", ...args]);
      return { kind: "gradient", stops, addColorStop: (at, color) => stops.push([at, color]) };
    },
    createPattern: (...args) => ({ kind: "pattern", args }),
  };
  return new Proxy(target, {
    get(t, key) {
      if (key in t) return t[key];
      if (key in props) return props[key];
      return (...args) => calls.push([key, ...args]);
    },
    set(t, key, value) {
      props[key] = value;
      calls.push(["set", key, value]);
      return true;
    },
  });
}
