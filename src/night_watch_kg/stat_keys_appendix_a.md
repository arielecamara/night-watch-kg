## Appendix A. Statistic property keys

Every key below is a `Measurement` property, written in approved `snake_case`. Types: `_mean`, `_median`, `_std`, `_nonzero_pct` = Float; `_min`, `_max` = Integer. Examples are format illustrations, not results.

### A.1 MA-XRF — 186 keys (`technique_code = MAXRF`)

| Key | Neo4j type | Required | Example | Purpose |
|---|---|---|---|---|
| `ar_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `ar_k` map/channel |
| `ar_k_median` | Float | yes | `38.0` | median of pixel values — `ar_k` map/channel |
| `ar_k_min` | Integer | yes | `0` | minimum pixel value — `ar_k` map/channel |
| `ar_k_max` | Integer | yes | `187` | maximum pixel value — `ar_k` map/channel |
| `ar_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `ar_k` map/channel |
| `ar_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `ar_k` map/channel |
| `as_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `as_k` map/channel |
| `as_k_median` | Float | yes | `38.0` | median of pixel values — `as_k` map/channel |
| `as_k_min` | Integer | yes | `0` | minimum pixel value — `as_k` map/channel |
| `as_k_max` | Integer | yes | `187` | maximum pixel value — `as_k` map/channel |
| `as_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `as_k` map/channel |
| `as_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `as_k` map/channel |
| `ba_l_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `ba_l` map/channel |
| `ba_l_median` | Float | yes | `38.0` | median of pixel values — `ba_l` map/channel |
| `ba_l_min` | Integer | yes | `0` | minimum pixel value — `ba_l` map/channel |
| `ba_l_max` | Integer | yes | `187` | maximum pixel value — `ba_l` map/channel |
| `ba_l_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `ba_l` map/channel |
| `ba_l_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `ba_l` map/channel |
| `bi_l_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `bi_l` map/channel |
| `bi_l_median` | Float | yes | `38.0` | median of pixel values — `bi_l` map/channel |
| `bi_l_min` | Integer | yes | `0` | minimum pixel value — `bi_l` map/channel |
| `bi_l_max` | Integer | yes | `187` | maximum pixel value — `bi_l` map/channel |
| `bi_l_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `bi_l` map/channel |
| `bi_l_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `bi_l` map/channel |
| `ca_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `ca_k` map/channel |
| `ca_k_median` | Float | yes | `38.0` | median of pixel values — `ca_k` map/channel |
| `ca_k_min` | Integer | yes | `0` | minimum pixel value — `ca_k` map/channel |
| `ca_k_max` | Integer | yes | `187` | maximum pixel value — `ca_k` map/channel |
| `ca_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `ca_k` map/channel |
| `ca_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `ca_k` map/channel |
| `cd_l_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `cd_l` map/channel |
| `cd_l_median` | Float | yes | `38.0` | median of pixel values — `cd_l` map/channel |
| `cd_l_min` | Integer | yes | `0` | minimum pixel value — `cd_l` map/channel |
| `cd_l_max` | Integer | yes | `187` | maximum pixel value — `cd_l` map/channel |
| `cd_l_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `cd_l` map/channel |
| `cd_l_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `cd_l` map/channel |
| `chisq_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `chisq` map/channel |
| `chisq_median` | Float | yes | `38.0` | median of pixel values — `chisq` map/channel |
| `chisq_min` | Integer | yes | `0` | minimum pixel value — `chisq` map/channel |
| `chisq_max` | Integer | yes | `187` | maximum pixel value — `chisq` map/channel |
| `chisq_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `chisq` map/channel |
| `chisq_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `chisq` map/channel |
| `cl_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `cl_k` map/channel |
| `cl_k_median` | Float | yes | `38.0` | median of pixel values — `cl_k` map/channel |
| `cl_k_min` | Integer | yes | `0` | minimum pixel value — `cl_k` map/channel |
| `cl_k_max` | Integer | yes | `187` | maximum pixel value — `cl_k` map/channel |
| `cl_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `cl_k` map/channel |
| `cl_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `cl_k` map/channel |
| `co_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `co_k` map/channel |
| `co_k_median` | Float | yes | `38.0` | median of pixel values — `co_k` map/channel |
| `co_k_min` | Integer | yes | `0` | minimum pixel value — `co_k` map/channel |
| `co_k_max` | Integer | yes | `187` | maximum pixel value — `co_k` map/channel |
| `co_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `co_k` map/channel |
| `co_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `co_k` map/channel |
| `continuum_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `continuum` map/channel |
| `continuum_median` | Float | yes | `38.0` | median of pixel values — `continuum` map/channel |
| `continuum_min` | Integer | yes | `0` | minimum pixel value — `continuum` map/channel |
| `continuum_max` | Integer | yes | `187` | maximum pixel value — `continuum` map/channel |
| `continuum_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `continuum` map/channel |
| `continuum_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `continuum` map/channel |
| `cr_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `cr_k` map/channel |
| `cr_k_median` | Float | yes | `38.0` | median of pixel values — `cr_k` map/channel |
| `cr_k_min` | Integer | yes | `0` | minimum pixel value — `cr_k` map/channel |
| `cr_k_max` | Integer | yes | `187` | maximum pixel value — `cr_k` map/channel |
| `cr_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `cr_k` map/channel |
| `cr_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `cr_k` map/channel |
| `cu_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `cu_k` map/channel |
| `cu_k_median` | Float | yes | `38.0` | median of pixel values — `cu_k` map/channel |
| `cu_k_min` | Integer | yes | `0` | minimum pixel value — `cu_k` map/channel |
| `cu_k_max` | Integer | yes | `187` | maximum pixel value — `cu_k` map/channel |
| `cu_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `cu_k` map/channel |
| `cu_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `cu_k` map/channel |
| `fe_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `fe_k` map/channel |
| `fe_k_median` | Float | yes | `38.0` | median of pixel values — `fe_k` map/channel |
| `fe_k_min` | Integer | yes | `0` | minimum pixel value — `fe_k` map/channel |
| `fe_k_max` | Integer | yes | `187` | maximum pixel value — `fe_k` map/channel |
| `fe_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `fe_k` map/channel |
| `fe_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `fe_k` map/channel |
| `hg_l_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `hg_l` map/channel |
| `hg_l_median` | Float | yes | `38.0` | median of pixel values — `hg_l` map/channel |
| `hg_l_min` | Integer | yes | `0` | minimum pixel value — `hg_l` map/channel |
| `hg_l_max` | Integer | yes | `187` | maximum pixel value — `hg_l` map/channel |
| `hg_l_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `hg_l` map/channel |
| `hg_l_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `hg_l` map/channel |
| `hg_m_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `hg_m` map/channel |
| `hg_m_median` | Float | yes | `38.0` | median of pixel values — `hg_m` map/channel |
| `hg_m_min` | Integer | yes | `0` | minimum pixel value — `hg_m` map/channel |
| `hg_m_max` | Integer | yes | `187` | maximum pixel value — `hg_m` map/channel |
| `hg_m_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `hg_m` map/channel |
| `hg_m_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `hg_m` map/channel |
| `k_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `k_k` map/channel |
| `k_k_median` | Float | yes | `38.0` | median of pixel values — `k_k` map/channel |
| `k_k_min` | Integer | yes | `0` | minimum pixel value — `k_k` map/channel |
| `k_k_max` | Integer | yes | `187` | maximum pixel value — `k_k` map/channel |
| `k_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `k_k` map/channel |
| `k_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `k_k` map/channel |
| `mn_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `mn_k` map/channel |
| `mn_k_median` | Float | yes | `38.0` | median of pixel values — `mn_k` map/channel |
| `mn_k_min` | Integer | yes | `0` | minimum pixel value — `mn_k` map/channel |
| `mn_k_max` | Integer | yes | `187` | maximum pixel value — `mn_k` map/channel |
| `mn_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `mn_k` map/channel |
| `mn_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `mn_k` map/channel |
| `ni_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `ni_k` map/channel |
| `ni_k_median` | Float | yes | `38.0` | median of pixel values — `ni_k` map/channel |
| `ni_k_min` | Integer | yes | `0` | minimum pixel value — `ni_k` map/channel |
| `ni_k_max` | Integer | yes | `187` | maximum pixel value — `ni_k` map/channel |
| `ni_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `ni_k` map/channel |
| `ni_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `ni_k` map/channel |
| `pb_l_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `pb_l` map/channel |
| `pb_l_median` | Float | yes | `38.0` | median of pixel values — `pb_l` map/channel |
| `pb_l_min` | Integer | yes | `0` | minimum pixel value — `pb_l` map/channel |
| `pb_l_max` | Integer | yes | `187` | maximum pixel value — `pb_l` map/channel |
| `pb_l_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `pb_l` map/channel |
| `pb_l_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `pb_l` map/channel |
| `pb_m_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `pb_m` map/channel |
| `pb_m_median` | Float | yes | `38.0` | median of pixel values — `pb_m` map/channel |
| `pb_m_min` | Integer | yes | `0` | minimum pixel value — `pb_m` map/channel |
| `pb_m_max` | Integer | yes | `187` | maximum pixel value — `pb_m` map/channel |
| `pb_m_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `pb_m` map/channel |
| `pb_m_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `pb_m` map/channel |
| `p_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `p_k` map/channel |
| `p_k_median` | Float | yes | `38.0` | median of pixel values — `p_k` map/channel |
| `p_k_min` | Integer | yes | `0` | minimum pixel value — `p_k` map/channel |
| `p_k_max` | Integer | yes | `187` | maximum pixel value — `p_k` map/channel |
| `p_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `p_k` map/channel |
| `p_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `p_k` map/channel |
| `rh_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `rh_k` map/channel |
| `rh_k_median` | Float | yes | `38.0` | median of pixel values — `rh_k` map/channel |
| `rh_k_min` | Integer | yes | `0` | minimum pixel value — `rh_k` map/channel |
| `rh_k_max` | Integer | yes | `187` | maximum pixel value — `rh_k` map/channel |
| `rh_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `rh_k` map/channel |
| `rh_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `rh_k` map/channel |
| `rh_l_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `rh_l` map/channel |
| `rh_l_median` | Float | yes | `38.0` | median of pixel values — `rh_l` map/channel |
| `rh_l_min` | Integer | yes | `0` | minimum pixel value — `rh_l` map/channel |
| `rh_l_max` | Integer | yes | `187` | maximum pixel value — `rh_l` map/channel |
| `rh_l_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `rh_l` map/channel |
| `rh_l_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `rh_l` map/channel |
| `se_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `se_k` map/channel |
| `se_k_median` | Float | yes | `38.0` | median of pixel values — `se_k` map/channel |
| `se_k_min` | Integer | yes | `0` | minimum pixel value — `se_k` map/channel |
| `se_k_max` | Integer | yes | `187` | maximum pixel value — `se_k` map/channel |
| `se_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `se_k` map/channel |
| `se_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `se_k` map/channel |
| `s_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `s_k` map/channel |
| `s_k_median` | Float | yes | `38.0` | median of pixel values — `s_k` map/channel |
| `s_k_min` | Integer | yes | `0` | minimum pixel value — `s_k` map/channel |
| `s_k_max` | Integer | yes | `187` | maximum pixel value — `s_k` map/channel |
| `s_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `s_k` map/channel |
| `s_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `s_k` map/channel |
| `sn_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `sn_k` map/channel |
| `sn_k_median` | Float | yes | `38.0` | median of pixel values — `sn_k` map/channel |
| `sn_k_min` | Integer | yes | `0` | minimum pixel value — `sn_k` map/channel |
| `sn_k_max` | Integer | yes | `187` | maximum pixel value — `sn_k` map/channel |
| `sn_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `sn_k` map/channel |
| `sn_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `sn_k` map/channel |
| `sn_l_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `sn_l` map/channel |
| `sn_l_median` | Float | yes | `38.0` | median of pixel values — `sn_l` map/channel |
| `sn_l_min` | Integer | yes | `0` | minimum pixel value — `sn_l` map/channel |
| `sn_l_max` | Integer | yes | `187` | maximum pixel value — `sn_l` map/channel |
| `sn_l_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `sn_l` map/channel |
| `sn_l_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `sn_l` map/channel |
| `sr_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `sr_k` map/channel |
| `sr_k_median` | Float | yes | `38.0` | median of pixel values — `sr_k` map/channel |
| `sr_k_min` | Integer | yes | `0` | minimum pixel value — `sr_k` map/channel |
| `sr_k_max` | Integer | yes | `187` | maximum pixel value — `sr_k` map/channel |
| `sr_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `sr_k` map/channel |
| `sr_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `sr_k` map/channel |
| `ti_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `ti_k` map/channel |
| `ti_k_median` | Float | yes | `38.0` | median of pixel values — `ti_k` map/channel |
| `ti_k_min` | Integer | yes | `0` | minimum pixel value — `ti_k` map/channel |
| `ti_k_max` | Integer | yes | `187` | maximum pixel value — `ti_k` map/channel |
| `ti_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `ti_k` map/channel |
| `ti_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `ti_k` map/channel |
| `y_si_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `y_si_k` map/channel |
| `y_si_k_median` | Float | yes | `38.0` | median of pixel values — `y_si_k` map/channel |
| `y_si_k_min` | Integer | yes | `0` | minimum pixel value — `y_si_k` map/channel |
| `y_si_k_max` | Integer | yes | `187` | maximum pixel value — `y_si_k` map/channel |
| `y_si_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `y_si_k` map/channel |
| `y_si_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `y_si_k` map/channel |
| `zn_k_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `zn_k` map/channel |
| `zn_k_median` | Float | yes | `38.0` | median of pixel values — `zn_k` map/channel |
| `zn_k_min` | Integer | yes | `0` | minimum pixel value — `zn_k` map/channel |
| `zn_k_max` | Integer | yes | `187` | maximum pixel value — `zn_k` map/channel |
| `zn_k_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `zn_k` map/channel |
| `zn_k_nonzero_pct` | Float | yes | `93.75` | percent of pixels with value > 0 — `zn_k` map/channel |

### A.2 RIS-SWIR — 30 keys (`technique_code = RISSWIR`)

| Key | Neo4j type | Required | Example | Purpose |
|---|---|---|---|---|
| `w1603_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `w1603` map/channel |
| `w1603_median` | Float | yes | `38.0` | median of pixel values — `w1603` map/channel |
| `w1603_min` | Integer | yes | `0` | minimum pixel value — `w1603` map/channel |
| `w1603_max` | Integer | yes | `187` | maximum pixel value — `w1603` map/channel |
| `w1603_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `w1603` map/channel |
| `w1201_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `w1201` map/channel |
| `w1201_median` | Float | yes | `38.0` | median of pixel values — `w1201` map/channel |
| `w1201_min` | Integer | yes | `0` | minimum pixel value — `w1201` map/channel |
| `w1201_max` | Integer | yes | `187` | maximum pixel value — `w1201` map/channel |
| `w1201_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `w1201` map/channel |
| `w1040_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `w1040` map/channel |
| `w1040_median` | Float | yes | `38.0` | median of pixel values — `w1040` map/channel |
| `w1040_min` | Integer | yes | `0` | minimum pixel value — `w1040` map/channel |
| `w1040_max` | Integer | yes | `187` | maximum pixel value — `w1040` map/channel |
| `w1040_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `w1040` map/channel |
| `w2100_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `w2100` map/channel |
| `w2100_median` | Float | yes | `38.0` | median of pixel values — `w2100` map/channel |
| `w2100_min` | Integer | yes | `0` | minimum pixel value — `w2100` map/channel |
| `w2100_max` | Integer | yes | `187` | maximum pixel value — `w2100` map/channel |
| `w2100_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `w2100` map/channel |
| `w1501_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `w1501` map/channel |
| `w1501_median` | Float | yes | `38.0` | median of pixel values — `w1501` map/channel |
| `w1501_min` | Integer | yes | `0` | minimum pixel value — `w1501` map/channel |
| `w1501_max` | Integer | yes | `187` | maximum pixel value — `w1501` map/channel |
| `w1501_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `w1501` map/channel |
| `w1099_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `w1099` map/channel |
| `w1099_median` | Float | yes | `38.0` | median of pixel values — `w1099` map/channel |
| `w1099_min` | Integer | yes | `0` | minimum pixel value — `w1099` map/channel |
| `w1099_max` | Integer | yes | `187` | maximum pixel value — `w1099` map/channel |
| `w1099_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `w1099` map/channel |

### A.3 Visible Colour — 15 keys (`technique_code = VISCOL`)

| Key | Neo4j type | Required | Example | Purpose |
|---|---|---|---|---|
| `r_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `r` map/channel |
| `r_median` | Float | yes | `38.0` | median of pixel values — `r` map/channel |
| `r_min` | Integer | yes | `0` | minimum pixel value — `r` map/channel |
| `r_max` | Integer | yes | `187` | maximum pixel value — `r` map/channel |
| `r_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `r` map/channel |
| `g_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `g` map/channel |
| `g_median` | Float | yes | `38.0` | median of pixel values — `g` map/channel |
| `g_min` | Integer | yes | `0` | minimum pixel value — `g` map/channel |
| `g_max` | Integer | yes | `187` | maximum pixel value — `g` map/channel |
| `g_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `g` map/channel |
| `b_mean` | Float | yes | `41.7` | mean of pixel values in the cell — `b` map/channel |
| `b_median` | Float | yes | `38.0` | median of pixel values — `b` map/channel |
| `b_min` | Integer | yes | `0` | minimum pixel value — `b` map/channel |
| `b_max` | Integer | yes | `187` | maximum pixel value — `b` map/channel |
| `b_std` | Float | yes | `12.4` | population standard deviation (ddof = 0) — `b` map/channel |
