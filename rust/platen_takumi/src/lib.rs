use std::sync::Arc;

use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyList};
use takumi::prelude::*;
use takumi::{
    measure, needs, parse_html, render, render_svg, uncovered_characters, write_animation,
};
use takumi_pdf::{PdfOptions, render as render_pdf_bytes};

fn parse_stylesheet_with_diagnostics(css: &[String]) -> (Arc<StyleSheet>, Vec<String>) {
    let mut diags: Vec<String> = Vec::new();
    match StyleSheet::parse_list(css) {
        Ok(sheet) => (Arc::new(sheet), diags),
        Err(err) => {
            diags.push(format!("css_parse: {err}"));
            (Arc::new(StyleSheet::parse_owned_list_loosy(css.to_vec())), diags)
        }
    }
}

fn build_parsed(html: &str) -> PyResult<(ParsedHtml, Arc<StyleSheet>, Vec<String>)> {
    let parsed = parse_html(html, FromHtmlOptions::default())
        .map_err(|e| PyValueError::new_err(format!("Takumi HTML parse error: {e}")))?;
    let (sheet, diags) = parse_stylesheet_with_diagnostics(&parsed.css);
    Ok((parsed, sheet, diags))
}

fn measured_to_py<'py>(
    py: Python<'py>,
    mnode: &MeasuredNode,
    node: Option<&Node>,
) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    let x = mnode.transform[4] as f64;
    let y = mnode.transform[5] as f64;
    d.set_item("x", x)?;
    d.set_item("y", y)?;
    d.set_item("width", mnode.width as f64)?;
    d.set_item("height", mnode.height as f64)?;
    if let Some(n) = node {
        d.set_item("tag", n.tag_name().unwrap_or(""))?;
        d.set_item("id", n.id().unwrap_or(""))?;
        d.set_item("class_name", n.class_name().unwrap_or(""))?;
    } else {
        d.set_item("tag", "")?;
        d.set_item("id", "")?;
        d.set_item("class_name", "")?;
    }

    let runs_list = PyList::empty(py);
    for run in &mnode.runs {
        let rd = PyDict::new(py);
        rd.set_item("text", &run.text)?;
        rd.set_item("x", run.x as f64)?;
        rd.set_item("y", run.y as f64)?;
        rd.set_item("width", run.width as f64)?;
        rd.set_item("height", run.height as f64)?;
        runs_list.append(rd)?;
    }
    d.set_item("runs", runs_list)?;

    let children_list = PyList::empty(py);
    let node_children: &[Node] = match node.map(|n| &n.kind) {
        Some(NodeKind::Container { children }) => children.as_slice(),
        _ => &[],
    };
    for (idx, child_m) in mnode.children.iter().enumerate() {
        let child_n = node_children.get(idx);
        children_list.append(measured_to_py(py, child_m, child_n)?)?;
    }
    d.set_item("children", children_list)?;
    Ok(d)
}

#[pyclass]
pub struct TakumiEngine {
    fonts: Fonts,
    font_count: usize,
}

#[pymethods]
impl TakumiEngine {
    #[new]
    fn new(font_bytes_list: Vec<Vec<u8>>) -> PyResult<Self> {
        let mut fonts = Fonts::default();
        let mut loaded = 0usize;
        for raw in font_bytes_list {
            let res = FontResource::new(raw);
            fonts
                .register(res)
                .map_err(|e| PyRuntimeError::new_err(format!("Font register error: {e}")))?;
            loaded += 1;
        }
        Ok(Self {
            fonts,
            font_count: loaded,
        })
    }

    #[getter]
    fn font_count(&self) -> usize {
        self.font_count
    }

    fn measure_html<'py>(
        &self,
        py: Python<'py>,
        html: &str,
        width: u32,
        height: u32,
    ) -> PyResult<Bound<'py, PyDict>> {
        let (parsed, sheet, diags) = build_parsed(html)?;
        let node_for_walk = parsed.node.clone();
        let opts = RenderOptions::builder()
            .viewport(Viewport::new((width.max(1), height.max(1))))
            .node(parsed.node)
            .fonts(&self.fonts)
            .stylesheet(sheet)
            .build();
        let measured = measure(opts)
            .map_err(|e| PyRuntimeError::new_err(format!("Takumi measure error: {e}")))?;
        let out = PyDict::new(py);
        out.set_item("tree", measured_to_py(py, &measured, Some(&node_for_walk))?)?;
        out.set_item("diagnostics", diags)?;
        Ok(out)
    }

    fn render_rgba<'py>(
        &self,
        py: Python<'py>,
        html: &str,
        width: u32,
        height: u32,
    ) -> PyResult<(Bound<'py, PyBytes>, u32, u32)> {
        let (parsed, sheet, _diags) = build_parsed(html)?;
        let opts = RenderOptions::builder()
            .viewport(Viewport::new((width.max(1), height.max(1))))
            .node(parsed.node)
            .fonts(&self.fonts)
            .stylesheet(sheet)
            .build();
        let bmp = py
            .allow_threads(|| render(opts))
            .map_err(|e| PyRuntimeError::new_err(format!("Takumi render error: {e}")))?;
        let w = bmp.width();
        let h = bmp.height();
        let raw = bmp.into_raw();
        Ok((PyBytes::new(py, &raw), w, h))
    }

    fn render_svg(&self, py: Python<'_>, html: &str, width: u32, height: u32) -> PyResult<String> {
        let (parsed, sheet, _diags) = build_parsed(html)?;
        let opts = SvgOptions::builder()
            .viewport(Viewport::new((width.max(1), height.max(1))))
            .node(parsed.node)
            .fonts(&self.fonts)
            .stylesheet(sheet)
            .build();
        py.allow_threads(|| render_svg(opts))
            .map_err(|e| PyRuntimeError::new_err(format!("Takumi SVG render error: {e}")))
    }

    fn render_pdf<'py>(
        &self,
        py: Python<'py>,
        html: &str,
        width: u32,
        height: u32,
    ) -> PyResult<Bound<'py, PyBytes>> {
        let (parsed, sheet, _diags) = build_parsed(html)?;
        let opts = PdfOptions::builder()
            .viewport(Viewport::new((width.max(1), height.max(1))))
            .node(parsed.node)
            .fonts(&self.fonts)
            .stylesheet(sheet)
            .build();
        let pdf_bytes = py
            .allow_threads(|| render_pdf_bytes(opts))
            .map_err(|e| PyRuntimeError::new_err(format!("Takumi PDF render error: {e}")))?;
        Ok(PyBytes::new(py, &pdf_bytes))
    }

    #[pyo3(signature = (html, width=800, height=600))]
    fn inspect_resources<'py>(
        &self,
        py: Python<'py>,
        html: &str,
        width: u32,
        height: u32,
    ) -> PyResult<Bound<'py, PyDict>> {
        let (parsed, sheet, diags) = build_parsed(html)?;
        let vp = Viewport::new((width.max(1), height.max(1)));
        let opts_needs = RenderOptions::builder()
            .viewport(vp)
            .node(parsed.node.clone())
            .fonts(&self.fonts)
            .stylesheet(Arc::clone(&sheet))
            .build();
        let rn = needs(opts_needs);

        let opts_chars = RenderOptions::builder()
            .viewport(vp)
            .node(parsed.node)
            .fonts(&self.fonts)
            .stylesheet(sheet)
            .build();
        let missing = uncovered_characters(opts_chars).unwrap_or_default();

        let out = PyDict::new(py);
        let imgs: Vec<String> = rn.images.into_iter().collect();
        let ffiles: Vec<String> = rn.font_files.into_iter().collect();
        let miss_strs: Vec<String> = missing.into_iter().map(|c| c.to_string()).collect();
        out.set_item("images", imgs)?;
        out.set_item("font_files", ffiles)?;
        out.set_item("missing_characters", miss_strs)?;
        out.set_item("diagnostics", diags)?;
        Ok(out)
    }

    #[pyo3(signature = (frames_html, fps=24, width=800, height=600, format="webp"))]
    fn write_animation<'py>(
        &self,
        py: Python<'py>,
        frames_html: Vec<String>,
        fps: u32,
        width: u32,
        height: u32,
        format: &str,
    ) -> PyResult<Bound<'py, PyBytes>> {
        if frames_html.is_empty() {
            return Err(PyValueError::new_err("frames_html must not be empty"));
        }
        let fps_safe = fps.max(1);
        let frame_ms = (1000u32 / fps_safe).max(11);
        let vp = Viewport::new((width.max(1), height.max(1)));
        let mut parsed_frames = Vec::with_capacity(frames_html.len());
        for fhtml in &frames_html {
            let (parsed, sheet, _) = build_parsed(fhtml)?;
            parsed_frames.push((parsed.node, sheet));
        }

        let scenes: Vec<SequentialScene<'_>> = parsed_frames
            .into_iter()
            .map(|(node, sheet)| {
                let opts = RenderOptions::builder()
                    .viewport(vp)
                    .node(node)
                    .fonts(&self.fonts)
                    .stylesheet(sheet)
                    .build();
                SequentialScene::builder()
                    .options(opts)
                    .duration_ms(frame_ms)
                    .build()
            })
            .collect();

        let anim_fmt = match format.to_ascii_lowercase().as_str() {
            "apng" | "png" => AnimationFormat::Apng(AnimatedPngOptions::default()),
            "gif" => AnimationFormat::Gif(AnimatedGifOptions::default()),
            _ => AnimationFormat::WebP(AnimatedWebpOptions::default()),
        };

        let mut buf: Vec<u8> = Vec::new();
        py.allow_threads(|| write_animation(&scenes, fps_safe, anim_fmt, &mut buf))
            .map_err(|e| PyRuntimeError::new_err(format!("Takumi animation error: {e}")))?;
        Ok(PyBytes::new(py, &buf))
    }
}

#[pymodule]
fn _takumi(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<TakumiEngine>()?;
    m.add("TAKUMI_CRATE_VERSION", "2.23.2")?;
    m.add("TAKUMI_PDF_CRATE_VERSION", "0.22.2")?;
    Ok(())
}
