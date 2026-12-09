/* global Vue, showError, showSuccess */

const LISTING_BULK_GA_COLUMNS = [
  { value: 'resolution', label: 'Resolution No' },
  { value: 'plenary', label: 'Plenary or Cttee' },
  { value: 'agenda_numbers', label: 'Agenda Item No' },
  { value: 'meeting', label: 'Meeting record (link parts)' },
  { value: 'date', label: 'Date' },
  { value: 'vote', label: 'Vote' },
  { value: 'draft_resolution', label: 'Draft' },
  { value: 'title', label: 'Title' },
];

const LISTING_BULK_SC_COLUMNS = [
  { value: 'meeting_record', label: 'Meeting record' },
  { value: 'date', label: 'Date' },
  { value: 'topic', label: 'Topic' },
  { value: 'press_release', label: 'Press release' },
];

const LISTING_BULK_GA_LINK_KEYS = ['resolution', 'meeting', 'draft_resolution', 'title'];
const LISTING_BULK_SC_LINK_KEYS = ['press_release'];

Vue.component('listing-bulk-toolbar', {
  props: {
    module: { type: String, required: true },
    listingSelectId: { type: String, default: 'listofmeetings' },
    languageSelectId: { type: String, default: 'listoflanguages' },
  },
  template: `
    <div class="listing-bulk-toolbar mt-2">
      <button type="button" class="btn btn-outline-info me-2" @click="toggleBulkPanel()">Bulk find &amp; replace</button>
      <button type="button" class="btn btn-outline-secondary me-2" @click="toggleDatePadPanel()">Fix date day padding</button>
      <div v-if="showBulkPanel" class="row mt-3">
        <div class="col-12">
          <div class="card border-info">
            <div class="card-body">
              <h5 class="card-title">Bulk find &amp; replace</h5>
              <p class="text-muted small mb-3">{{ bulkIntro }}</p>
              <div class="row g-3 mb-3">
                <div class="col-md-4">
                  <label class="form-label">Column</label>
                  <select v-model="bulkColumn" class="form-select" @change="onBulkColumnChange()">
                    <option v-for="c in columnOptions" :key="c.value" :value="c.value">{{ c.label }}</option>
                  </select>
                </div>
                <div v-if="bulkIsLinkColumn" class="col-md-4">
                  <label class="form-label">Link column part</label>
                  <select v-model="bulkPart" class="form-select" @change="invalidateBulkPreview()">
                    <option value="all">All parts (prefix, link text, URL, sufix)</option>
                    <option value="prefix">Prefix</option>
                    <option value="text">Link text</option>
                    <option value="link">URL</option>
                    <option value="sufix">Sufix</option>
                  </select>
                </div>
              </div>
              <div class="row g-3 mb-3">
                <div class="col-md-6">
                  <label class="form-label">Find value (exact substring)</label>
                  <input type="text" class="form-control" v-model="bulkFind" @input="invalidateBulkPreview()">
                </div>
                <div class="col-md-6">
                  <label class="form-label">Replace with</label>
                  <input type="text" class="form-control" v-model="bulkReplace" @input="invalidateBulkPreview()">
                </div>
              </div>
              <button type="button" class="btn btn-info me-2" :disabled="bulkInProgress" @click="runBulkPreview()">Preview matches</button>
              <button type="button" class="btn btn-secondary" @click="toggleBulkPanel()">Close</button>
              <p v-if="bulkResultMessage" class="small mt-3 mb-0">{{ bulkResultMessage }}</p>
              <listing-bulk-preview-table :preview="bulkPreview" :can-apply="bulkCanApply" :in-progress="bulkInProgress"
                apply-label="Apply updates" @apply="runBulkApply()" />
            </div>
          </div>
        </div>
      </div>
      <div v-if="showDatePadPanel" class="row mt-3">
        <div class="col-12">
          <div class="card border-secondary">
            <div class="card-body">
              <h5 class="card-title">Fix date day padding</h5>
              <p class="text-muted small mb-3">{{ datePadIntro }}</p>
              <button type="button" class="btn btn-secondary me-2" :disabled="datePadInProgress" @click="runDatePadPreview()">Preview date fixes</button>
              <button type="button" class="btn btn-outline-secondary" @click="toggleDatePadPanel()">Close</button>
              <p v-if="datePadResultMessage" class="small mt-3 mb-0">{{ datePadResultMessage }}</p>
              <listing-bulk-preview-table :preview="datePadPreview" :can-apply="datePadCanApply" :in-progress="datePadInProgress"
                apply-label="Apply date fixes" @apply="runDatePadApply()" />
            </div>
          </div>
        </div>
      </div>
    </div>
  `,
  data() {
    return {
      showBulkPanel: false,
      showDatePadPanel: false,
      bulkColumn: 'date',
      bulkPart: 'all',
      bulkFind: '',
      bulkReplace: '',
      bulkInProgress: false,
      bulkPreview: null,
      bulkPreviewParams: null,
      bulkResultMessage: '',
      datePadInProgress: false,
      datePadPreview: null,
      datePadPreviewParams: null,
      datePadResultMessage: '',
    };
  },
  computed: {
    bulkUrl() {
      return this.module === 'ga' ? './bulk_update_ga' : './bulk_update_sc';
    },
    dateUrl() {
      return this.module === 'ga' ? './fix_ga_dates' : './fix_sc_dates';
    },
    columnOptions() {
      return this.module === 'ga' ? LISTING_BULK_GA_COLUMNS : LISTING_BULK_SC_COLUMNS;
    },
    linkColumnKeys() {
      return this.module === 'ga' ? LISTING_BULK_GA_LINK_KEYS : LISTING_BULK_SC_LINK_KEYS;
    },
    bulkIsLinkColumn() {
      return this.linkColumnKeys.includes(this.bulkColumn);
    },
    bulkIntro() {
      return `Uses listing and Language (${this.languageLabel()}). Updates existing rows only; nothing is deleted. Preview first, then apply.`;
    },
    datePadIntro() {
      if (this.module === 'ga') {
        return `Pads single-digit days (e.g. 7 April → 07 April) in Date and in Meeting/Vote text for the Meeting Record / Date / Vote column (${this.languageLabel()}). Preview first.`;
      }
      return `Pads single-digit days in the Date column for ${this.languageLabel()}. Preview first.`;
    },
    bulkCanApply() {
      if (!this.bulkPreview || !this.bulkPreview.dry_run || !this.bulkPreview.records_matched) return false;
      return this.bulkPreviewParams === this.bulkParamsKey();
    },
    datePadCanApply() {
      if (!this.datePadPreview || !this.datePadPreview.dry_run || !this.datePadPreview.records_matched) return false;
      return this.datePadPreviewParams === this.datePadParamsKey();
    },
  },
  methods: {
    languageLabel() {
      const el = document.getElementById(this.languageSelectId);
      const raw = el ? el.value : 'EN';
      return { EN: 'English', FR: 'French', ES: 'Spanish' }[raw] || raw;
    },
    languageParam() {
      const el = document.getElementById(this.languageSelectId);
      const raw = (el ? el.value : 'EN').toLowerCase();
      return raw === 'fr' || raw === 'es' ? raw : 'en';
    },
    listingId() {
      const el = document.getElementById(this.listingSelectId);
      return el ? el.value : '';
    },
    bulkParamsKey() {
      return JSON.stringify({
        listing_id: this.listingId(),
        language: this.languageParam(),
        column: this.bulkColumn,
        part: this.bulkPart,
        find: this.bulkFind,
        replace: this.bulkReplace,
      });
    },
    datePadParamsKey() {
      return JSON.stringify({
        listing_id: this.listingId(),
        language: this.languageParam(),
        action: 'fix_date_pad',
        module: this.module,
      });
    },
    invalidateBulkPreview() {
      this.bulkPreview = null;
      this.bulkPreviewParams = null;
      this.bulkResultMessage = '';
    },
    invalidateDatePadPreview() {
      this.datePadPreview = null;
      this.datePadPreviewParams = null;
      this.datePadResultMessage = '';
    },
    onBulkColumnChange() {
      if (!this.bulkIsLinkColumn) this.bulkPart = 'all';
      this.invalidateBulkPreview();
    },
    toggleBulkPanel() {
      this.showBulkPanel = !this.showBulkPanel;
      if (this.showBulkPanel) this.showDatePadPanel = false;
      if (!this.showBulkPanel) {
        this.invalidateBulkPreview();
        this.bulkFind = '';
        this.bulkReplace = '';
      }
    },
    toggleDatePadPanel() {
      this.showDatePadPanel = !this.showDatePadPanel;
      if (this.showDatePadPanel) this.showBulkPanel = false;
      if (!this.showDatePadPanel) this.invalidateDatePadPreview();
    },
    onListingOrLanguageChange() {
      this.invalidateBulkPreview();
      this.invalidateDatePadPreview();
    },
    async runBulkPreview() {
      if (!this.bulkFind) {
        showError('Enter a find value.');
        return;
      }
      const formData = new FormData();
      formData.append('listing_id', this.listingId());
      formData.append('language', this.languageParam());
      formData.append('column', this.bulkColumn);
      formData.append('part', this.bulkPart);
      formData.append('find', this.bulkFind);
      formData.append('replace', this.bulkReplace);
      formData.append('dry_run', '1');
      this.bulkInProgress = true;
      try {
        const response = await fetch(this.bulkUrl, { method: 'POST', body: formData });
        const data = await response.json();
        if (!response.ok) {
          showError(data.message || 'Preview failed.');
          return;
        }
        this.bulkPreview = data;
        this.bulkPreviewParams = this.bulkParamsKey();
        this.bulkResultMessage = data.message || '';
        showSuccess(data.message || 'Preview ready.');
      } catch (err) {
        showError('Preview failed: ' + err.message);
      } finally {
        this.bulkInProgress = false;
      }
    },
    async runBulkApply() {
      if (!this.bulkCanApply) return;
      if (!window.confirm(`Apply find/replace to ${this.bulkPreview.records_matched} row(s)?`)) return;
      const formData = new FormData();
      formData.append('listing_id', this.listingId());
      formData.append('language', this.languageParam());
      formData.append('column', this.bulkColumn);
      formData.append('part', this.bulkPart);
      formData.append('find', this.bulkFind);
      formData.append('replace', this.bulkReplace);
      this.bulkInProgress = true;
      try {
        const response = await fetch(this.bulkUrl, { method: 'POST', body: formData });
        const data = await response.json();
        if (!response.ok) {
          showError(data.message || 'Apply failed.');
          return;
        }
        showSuccess(data.message || 'Updates applied.');
        this.invalidateBulkPreview();
      } catch (err) {
        showError('Apply failed: ' + err.message);
      } finally {
        this.bulkInProgress = false;
      }
    },
    async runDatePadPreview() {
      const formData = new FormData();
      formData.append('listing_id', this.listingId());
      formData.append('language', this.languageParam());
      formData.append('dry_run', '1');
      this.datePadInProgress = true;
      try {
        const response = await fetch(this.dateUrl, { method: 'POST', body: formData });
        const data = await response.json();
        if (!response.ok) {
          showError(data.message || 'Preview failed.');
          return;
        }
        this.datePadPreview = data;
        this.datePadPreviewParams = this.datePadParamsKey();
        this.datePadResultMessage = data.message || '';
        showSuccess(data.message || 'Preview ready.');
      } catch (err) {
        showError('Preview failed: ' + err.message);
      } finally {
        this.datePadInProgress = false;
      }
    },
    async runDatePadApply() {
      if (!this.datePadCanApply) return;
      if (!window.confirm(`Apply date padding to ${this.datePadPreview.records_matched} row(s)?`)) return;
      const formData = new FormData();
      formData.append('listing_id', this.listingId());
      formData.append('language', this.languageParam());
      this.datePadInProgress = true;
      try {
        const response = await fetch(this.dateUrl, { method: 'POST', body: formData });
        const data = await response.json();
        if (!response.ok) {
          showError(data.message || 'Apply failed.');
          return;
        }
        showSuccess(data.message || 'Date fixes applied.');
        this.invalidateDatePadPreview();
      } catch (err) {
        showError('Apply failed: ' + err.message);
      } finally {
        this.datePadInProgress = false;
      }
    },
  },
});

Vue.component('listing-bulk-preview-table', {
  props: ['preview', 'canApply', 'inProgress', 'applyLabel'],
  template: `
    <div v-if="preview">
      <div v-if="preview.preview && preview.preview.length" class="table-responsive mt-3">
        <table class="table table-sm table-bordered">
          <thead><tr><th>Record</th><th>Field</th><th>Before</th><th>After</th></tr></thead>
          <tbody>
            <template v-for="row in preview.preview">
              <tr v-for="(fld, idx) in row.fields" :key="row.Veto_id + fld.name + idx">
                <td v-if="idx === 0" :rowspan="row.fields.length">{{ row.Veto_id }}</td>
                <td><code>{{ fld.name }}</code></td>
                <td class="small text-break">{{ fld.before }}</td>
                <td class="small text-break">{{ fld.after }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div v-if="preview.dry_run" class="mt-3 border-top pt-3">
        <p v-if="preview.records_matched === 0" class="text-muted small">No matching rows.</p>
        <p v-else-if="!canApply" class="text-warning small">Settings changed after preview — preview again.</p>
        <button v-if="canApply" type="button" class="btn btn-primary" :disabled="inProgress" @click="$emit('apply')">
          {{ applyLabel }} to {{ preview.records_matched }} row(s)
        </button>
      </div>
    </div>
  `,
});