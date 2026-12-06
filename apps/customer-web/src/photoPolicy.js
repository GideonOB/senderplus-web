const DEFAULT_FORMATS = ["JPEG", "PNG", "WEBP", "GIF"];
const EXTENSIONS = { JPG: "JPEG", JPEG: "JPEG", PNG: "PNG", WEBP: "WEBP", GIF: "GIF" };

export function photoPolicy(data) {
  const formats = Array.isArray(data?.formats) && data.formats.length ? data.formats : DEFAULT_FORMATS;
  const limit = data?.max_input_bytes || 10 * 1024 * 1024;
  const description = `${formats.join(", ")} up to ${limit / 1048576} MB. Export HEIC photos as JPEG.`;
  return {
    description,
    accept: Object.entries(EXTENSIONS).filter(([, format]) => formats.includes(format)).map(([key]) => `.${key.toLowerCase()}`).join(","),
    error(file) {
      if (!file) return "";
      const extension = EXTENSIONS[file.name.split(".").at(-1).toUpperCase()];
      const mime = /^image\/(jpeg|png|webp|gif)$/i.exec(file.type)?.[1]?.toUpperCase();
      if (file.size > limit) return `Choose a photo no larger than ${limit / 1048576} MB.`;
      if (!formats.includes(extension) && !formats.includes(mime)) return `Choose a supported photo. ${description}`;
      return "";
    },
  };
}
