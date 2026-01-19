import os
import shutil
import zipfile
from flask import Flask, render_template, request, send_file, jsonify
from PyPDF2 import PdfMerger

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 350 * 1024 * 1024  # Limite de 350 MB

progress = {"current": 0, "total": 0}

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/upload", methods=["POST"])
def upload():
    global progress

    if "file" not in request.files:
        return "Nenhum arquivo enviado", 400

    uploaded_zip = request.files["file"]
    if uploaded_zip.filename == "":
        return "Arquivo inválido", 400

    # Limpa temporários anteriores
    temp_dir = "temp_upload"
    extract_dir = os.path.join(temp_dir, "extraido")
    output_dir = os.path.join(temp_dir, "PDFs_Finalizados")

    for p in [temp_dir, extract_dir, output_dir]:
        if os.path.exists(p):
            shutil.rmtree(p, ignore_errors=True)
    os.makedirs(extract_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    # Salva e extrai o zip
    zip_path = os.path.join(temp_dir, "entrada.zip")
    uploaded_zip.save(zip_path)

    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_dir)
    except zipfile.BadZipFile:
        return "Arquivo ZIP inválido ou corrompido", 400

    # Detecta a raiz real (alguns ZIPs têm uma única pasta dentro)
    entries = [e for e in os.listdir(extract_dir) if not e.startswith("__MACOSX")]
    if len(entries) == 1 and os.path.isdir(os.path.join(extract_dir, entries[0])):
        base_dir = os.path.join(extract_dir, entries[0])
    else:
        base_dir = extract_dir

    # Lista apenas subpastas imediatas da raiz
    subpastas = [
        f for f in os.listdir(base_dir)
        if os.path.isdir(os.path.join(base_dir, f))
    ]

    # Inicializa progresso
    progress["total"] = len(subpastas)
    progress["current"] = 0

    # Processa cada subpasta gerando UM PDF por unidade
    for idx, folder_name in enumerate(sorted(subpastas), start=1):
        folder_path = os.path.join(base_dir, folder_name)

        pdfs = []
        for root, _, files in os.walk(folder_path):
            for file in files:
                if file.lower().endswith(".pdf"):
                    pdfs.append(os.path.join(root, file))
        pdfs.sort()

        if pdfs:
            merger = PdfMerger()
            try:
                for pdf in pdfs:
                    merger.append(pdf)
                output_path = os.path.join(output_dir, f"{folder_name}.pdf")
                merger.write(output_path)
            except Exception as e:
                print(f"Erro ao salvar PDF {folder_name}: {str(e)}")
            finally:
                merger.close()

        # Atualiza progresso de 1 em 1 unidade
        progress["current"] = idx

    # Finaliza progresso
    progress["current"] = progress["total"]

    # Compacta a pasta inteira com os PDFs separados
    try:
        final_zip = shutil.make_archive("PDFs_Finalizados", 'zip', temp_dir, "PDFs_Finalizados")
    except Exception as e:
        return f"❌ Erro ao gerar o ZIP: {str(e)}", 500

    return send_file(final_zip, as_attachment=True)

@app.route("/progress")
def get_progress():
    global progress
    if progress["total"] == 0:
        return jsonify({"percent": 0})
    percent = int((progress["current"] / progress["total"]) * 100)
    return jsonify({"percent": percent})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

