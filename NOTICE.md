# NOTICE: data sources and credits

The code in this repository is licensed under EUPL-1.2 (see [LICENSE](LICENSE)). The graph (the Neo4j
dump attached to the GitHub Release, and the figures in `docs/img/`) is **derived from** the external
sources below. Each source keeps its own licence. If you reuse the graph or its figures, cite the
sources as shown here.

**How the data were processed.** The source images were aligned onto the project's millimetre frame
`NW-CRS-v1`. Their pixel values were then aggregated onto the 2 × 2 mm grid as per-cell summary
statistics (mean, median, minimum, maximum, standard deviation and, for MA-XRF, the percentage of
non-zero pixels). The graph contains these per-cell values only, not the original images. The values
were aligned and aggregated onto the 2 mm grid by this project, and the source datasets are not
responsible for any errors this introduced.

## 1. MA-XRF element maps (`MAB9PV`)

- **Citation** (as given by the Rijksmuseum Research Data Repository):

  van Loon, Annelies; De Keyser, Nouchka; Krekeler, Anna; Gabrieli, Francesca; Smelt, Susan; Gonzalez, Victor, 2026, "Macroscopic X-ray fluorescence imaging spectroscopy (MA-XRF) of The Night Watch: processed and stitched elemental distribution maps", https://doi.org/10.82382/RIJKS_RD/MAB9PV, Rijksmuseum RDR, V1

- **Licence:** [CC BY 4.0](http://creativecommons.org/licenses/by/4.0)
- **Link:** <https://doi.org/10.82382/RIJKS_RD/MAB9PV>
- **Used for:** the 31 MA-XRF maps (`Event` `event_maxrf_MAB9PV`, `MAXRF` measurements) and the
  reference frame `NW-CRS-v1`.

## 2. RIS-SWIR false-colour images (`Y0FDLX`)

- **Citation** (as given by the Rijksmuseum Research Data Repository):

  Gabrieli, Francesca; Delaney, John K.; Loon, Annelies van; Gonzalez, Victor; Erdmann, Robert G., 2026, "RIS-SWIR false colour images of The Night Watch", https://doi.org/10.82382/RIJKS_RD/Y0FDLX, Rijksmuseum RDR, V1

- **Licence:** [CC BY 4.0](http://creativecommons.org/licenses/by/4.0)
- **Link:** <https://doi.org/10.82382/RIJKS_RD/Y0FDLX>
- **Used for:** the two false-colour images, 6 channels (`Event` `event_risswir_Y0FDLX`, `RISSWIR`
  measurements).

## 3. Visible-colour image of the painting (IIIF `PJEZO`)

- **Source:** the Rijksmuseum's public IIIF image of *The Night Watch* (SK-C-5), image service
  <https://iiif.micr.io/PJEZO>. It is the image linked from the museum's record for the painting
  (`https://iiif.micr.io/PJEZO/full/max/0/default.jpg`).
- **Rights:** Public Domain, as stated in the museum record:
  [Public Domain Mark 1.0](https://creativecommons.org/publicdomain/mark/1.0/)
- **Object credit line** (from the museum record): Rembrandt van Rijn, *The Night Watch*, 1642,
  Rijksmuseum, Amsterdam, SK-C-5. On loan from the City of Amsterdam.
- **Used for:** the `VISCOL` measurements (`Event` `event_viscol_PJEZO`). The Dog outline and the
  division of the dog into parts (`docs/figures/`) were drawn on this image.

## 4. Rijksmuseum Linked Art record of the painting

- **Record:** <https://id.rijksmuseum.nl/200107928> (Linked Art JSON-LD), stored as `Painting.museum_uri`.
- **Licence of the metadata record:** [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)
- **Used for:** the link from the `Painting` node to the museum's catalogue data. Catalogue facts
  stay in the record and are not copied into the graph.

## 5. Getty Art & Architecture Thesaurus (AAT)

- **Credit line** (as requested by the Getty): Contains information from the J. Paul Getty Trust,
  Getty Research Institute, Art & Architecture Thesaurus, which is made available under the ODC
  Attribution License.
- **Licence:** [Open Data Commons Attribution License (ODC-By) 1.0](https://opendatacommons.org/licenses/by/1-0/)
- **Link:** <https://vocab.getty.edu/>
- **Used for:** the concept URIs and preferred labels in `aat_uri` / `aat_label` on the `Painting` and
  `Event` nodes (`300033618`, `300438508`, `300438632`, `300134530`).
