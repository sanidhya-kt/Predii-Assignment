# Vehicle Specification Finder

Ask a question about the supplied 2014 F-150 workshop manual and get JSON you can check against the PDF. Each answer contains the component, specification type, value, unit, PDF page, section and supporting text. Page numbers start at 1 and refer to the PDF viewer.

## Run it

Open a terminal in this folder. Use Python 3.11–3.13 and a local installation of Ollama. The first setup needs internet access for Python packages and model weights.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ollama pull llama3.2
python -m vehicle_specs index
python -m vehicle_specs ask "What is the stabilizer bar link nut torque for the SVT Raptor?"
```

If Ollama reports a connection error, start the Ollama app or run `ollama serve` in a second terminal. Leave it running during questions. The index command uses the service manual in the project root. Use `python -m vehicle_specs index --pdf "path/to/manual.pdf"` to index a different copy. Run the commands from the same project directory. Indexing replaces the saved index.

The embedding model downloads automatically on first use. Once both models are on your machine, you can set `export HF_HUB_OFFLINE=1` to use the cached embedding model. Questions run locally through Ollama. To save an answer, redirect the ask command's standard output to a JSON file.

## Follow one question through the code

Start with “What is the stabilizer bar link nut torque for the SVT Raptor?”

1. **Read the source.** On PDF page 59 the 4WD front suspension table has adjacent rows for stabilizer bar link nuts. The general row says 70 Nm. The SVT Raptor row says 80 Nm. The column heading tells us what the number measures.
2. **Build the index once.** PyMuPDF reads the text and detects specification grids. We attach column labels to recognized rows and carry the section heading and page number with them. Procedure text becomes short passages with one line of overlap. Sentence Transformers turns each passage into a numerical vector called an embedding. NumPy saves the normalized vectors and matching passages together in `.manual_index/manual.npz`.
3. **Find the evidence for each question.** The same encoder turns the question into a vector. A dot product between normalized vectors measures similarity. Shared words give a small bonus to exact matches such as part identifiers or variant names. The five highest-scoring passages go to extraction.
4. **Verify applicability.** The extractor normalizes terms such as “inch-pounds” and “pints,” then checks component words, section qualifications, field type, and requested unit. For a matching table row, Llama reads the requested field and the program checks the result against the labeled cell. Prose answers require a supporting excerpt containing the measurement.
5. **Return an outcome.** Every successful query returns an object with a status, message, and results array. The Raptor question produces:

```json
{
  "status": "answered",
  "message": "Verified against the cited manual passage.",
  "results": [{
    "component": "Stabilizer bar link nuts (SVT Raptor)",
    "spec_type": "Torque",
    "value": "80",
    "unit": "Nm",
    "page": 59,
    "section": "SECTION 204-01B: Front Suspension — Four Wheel Drive (4WD)",
    "evidence": "Torque | Description: Stabilizer bar link nuts (SVT Raptor) | Nm: 80 | lb-ft: 59"
  }]
}
```

The value is a string because the same field can hold a number, a range or a part identifier. A part number has an empty unit. Evidence from a table is the extracted row with its column labels.

For a request such as “Torque for brake caliper bolts?”, the program can find several different fasteners. It asks the user to specify one. A shortened example:

```json
{"status":"needs_clarification","message":"Which specification do you mean? Brake caliper flow bolt or brake caliper guide pin bolts?","results":[]}
```

For an unsupported vehicle or a missing part number it returns:

```json
{"status":"insufficient_evidence","message":"I don’t have a verified answer for that question in the 2014 Ford F-150 manual.","results":[]}
```

Submit a fresh question with the requested detail to resolve an ambiguity. Asking explicitly for all variants allows several verified rows in the result. Existing CLI consumers should read the records under `results`. Rebuild older indexes with `python -m vehicle_specs index` to include recovered torque rows.

## How the pieces fit

| Role | Where to look | Responsibility |
| --- | --- | --- |
| Model | `vehicle_specs/models.py` | Defines the data shared across the pipeline: a source passage and a specification. |
| View | `vehicle_specs/__main__.py` | Reads terminal arguments and displays JSON or an error. |
| Controller | `vehicle_specs/controller.py` | Coordinates the index and ask commands. |
| Services | `vehicle_specs/services/` | `manual.py` understands PDF layout, `search.py` builds and searches the index, and `extraction.py` talks to Ollama and checks evidence. |

If a page is missing from results, look at the reader and search first. If the correct row was found but the wrong component was chosen, look at extraction. A different user interface could call the same controller.

## Check the results

With the index built and Ollama running:

```sh
VEHICLE_SPECS_LIVE=1 python -m unittest discover -s tests -v
```

The live checks look for the correct page among the five retrieved passages before checking the answer. They cover the Raptor and RWD torques, the trailer brake control module bolt part number (W707628, page 851), the Ford 8.8-inch rear axle lubricant capacity (2.84 L, page 258), and an unrelated electric school bus question. These are spot checks against one manual.

## Design choices and limitations

A local NumPy index is small enough to scan directly for this assignment. MiniLM handles differences in wording, and retaining table labels helps distinguish Nm, lb-ft and lb-in. Generating the index once saves rereading all 852 pages for each question.

The reader targets this manual's text layer, headers and table layout. Unrecognized tables fall back to text extraction, where columns can lose their alignment. References to other sections are not followed automatically. The top five passages can omit a relevant variant. Word matching is conservative: unfamiliar synonyms may yield insufficient evidence, and overlapping component names can still be ambiguous. Check the cited section and row when interpreting an answer.

For a next iteration, add a larger set of questions covering ambiguous components and tables that continue across pages. Measure how often retrieval finds the right page separately from how often the final value and unit are correct. Those measurements would show whether to improve PDF parsing, ranking or extraction first.
