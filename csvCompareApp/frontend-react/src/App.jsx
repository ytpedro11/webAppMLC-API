import { useMemo, useState } from 'react';

const backendUrl = 'http://127.0.0.1:8000';

const fileTypes = ['MLC', 'ASCAP', 'BMI'];

const createFilterState = () => ({
  column: '',
  values: [],
  selected: [],
  search: '',
  loading: false,
  message: '',
  previewColumns: [],
  previewRows: [],
  downloadPath: '',
});

const createFileState = () => ({
  option: '',
  file: null,
  fileName: '',
  type: '',
  columns: [],
  compareColumn: '',
  displayColumns: [],
  columnLoading: false,
  statusMessage: '',
  filter: createFilterState(),
  generate: {
    base: '',
    value: '',
    loading: false,
    status: '',
    downloadPath: '',
  },
});

const buildDownloadUrl = (path) => {
  if (!path) return '';
  if (path.startsWith('http')) return path;
  return `${backendUrl}${path}`;
};

const formatCellValue = (value) => {
  if (value === null || value === undefined || value === '') return '(blank)';
  return String(value);
};

async function requestJson(url, options) {
  const res = await fetch(url, options);
  let data;
  try {
    data = await res.json();
  } catch {
    throw new Error('Unable to parse server response.');
  }

  if (!res.ok || data?.error) {
    throw new Error(data?.error || 'Request failed.');
  }
  return data;
}

async function downloadCsvAsFile(downloadPath, fallbackName) {
  if (!downloadPath) {
    throw new Error('Missing download path from server.');
  }
  const resp = await fetch(buildDownloadUrl(downloadPath));
  if (!resp.ok) {
    throw new Error('Unable to download generated CSV.');
  }
  const blob = await resp.blob();
  const fileName = downloadPath.split('/').pop() || fallbackName;
  return new File([blob], fileName, { type: 'text/csv' });
}

function App() {
  const [files, setFiles] = useState(() => ({
    1: createFileState(),
    2: createFileState(),
  }));

  const [compareState, setCompareState] = useState({
    loading: false,
    message: '',
    error: '',
    counts: null,
    previewColumns: [],
    previewRows: [],
    downloadPath: '',
  });

  const [fetchState, setFetchState] = useState({
    type: 'ipi',
    value: '',
    loading: false,
    message: '',
    previewColumns: [],
    previewRows: [],
    downloadPath: '',
  });

  const [suggestionsState, setSuggestionsState] = useState({
    term: '',
    loading: false,
    loadingSelections: false,
    suggestions: [],
    selected: [],
    results: [],
    error: '',
  });

  const [artistSearchState, setArtistSearchState] = useState({
    type: 'ipi',
    value: '',
    loading: false,
    result: null,
    error: '',
  });

  const [fullCompareState, setFullCompareState] = useState({
    ipi: '',
    name: '',
    loading: false,
    result: null,
    error: '',
  });

  const updateFile = (id, updater) => {
    setFiles((prev) => {
      const next = typeof updater === 'function' ? updater(prev[id]) : { ...prev[id], ...updater };
      return { ...prev, [id]: next };
    });
  };

  const resetFilterState = (file) => ({
    ...file,
    filter: createFilterState(),
  });

  const handleOptionChange = (id, option) => {
    updateFile(id, (file) => ({
      ...file,
      option,
      statusMessage: '',
      filter: option === 'upload' ? file.filter : createFilterState(),
    }));
  };

  const loadColumns = async (id, file) => {
    if (!file) return;
    updateFile(id, (current) => ({ ...current, columnLoading: true, statusMessage: '' }));

    try {
      const formData = new FormData();
      formData.append('file', file);
      const data = await requestJson(`${backendUrl}/columns/`, {
        method: 'POST',
        body: formData,
      });

      updateFile(id, (current) => {
        const nextColumns = data.columns ?? [];
        const nextCompare = nextColumns.includes(current.compareColumn)
          ? current.compareColumn
          : nextColumns[0] ?? '';
        return {
          ...current,
          file,
          columnLoading: false,
          columns: nextColumns,
          compareColumn: nextCompare,
          displayColumns: nextColumns,
          filter: {
            ...createFilterState(),
            column: nextColumns[0] ?? '',
          },
          statusMessage: nextColumns.length
            ? `Loaded ${nextColumns.length} columns from ${file.name}.`
            : 'No columns returned for this CSV.',
        };
      });
    } catch (error) {
      console.error(error);
      updateFile(id, (current) => ({
        ...current,
        columnLoading: false,
        statusMessage: `Failed to load columns: ${error.message}`,
      }));
    }
  };

  const handleFileUpload = async (id, file) => {
    if (!file) return;
    updateFile(id, (current) => resetFilterState({
      ...current,
      file,
      fileName: file.name,
      option: 'upload',
    }));
    await loadColumns(id, file);
  };

  const toggleDisplayColumn = (id, column) => {
    updateFile(id, (current) => {
      const exists = current.displayColumns.includes(column);
      const next = exists
        ? current.displayColumns.filter((col) => col !== column)
        : [...current.displayColumns, column];
      return { ...current, displayColumns: next };
    });
  };

  const loadFilterValues = async (id) => {
    const fileState = files[id];
    if (!fileState.file) {
      alert('Please upload or generate a CSV first.');
      return;
    }

    const column = fileState.filter.column || fileState.columns[0];
    if (!column) {
      alert('Please choose a column to filter.');
      return;
    }

    updateFile(id, (current) => ({
      ...current,
      filter: {
        ...current.filter,
        column,
        loading: true,
        message: 'Loading unique values...'
      },
    }));

    try {
      const formData = new FormData();
      formData.append('csv_file', fileState.file);
      formData.append('column_name', column);
      const data = await requestJson(`${backendUrl}/filter/upload/values/`, {
        method: 'POST',
        body: formData,
      });

      const values = data.unique_values ?? [];
      updateFile(id, (current) => ({
        ...current,
        filter: {
          ...current.filter,
          loading: false,
          values,
          selected: values,
          message: values.length
            ? `Loaded ${values.length} unique values for ${column}.`
            : `No values found for ${column}.`,
        },
      }));
    } catch (error) {
      updateFile(id, (current) => ({
        ...current,
        filter: {
          ...current.filter,
          loading: false,
          message: `Error: ${error.message}`,
        },
      }));
    }
  };

  const applyFilter = async (id) => {
    const fileState = files[id];
    const { file, filter } = fileState;

    if (!file) {
      alert('Please upload or generate a CSV first.');
      return;
    }
    if (!filter.column) {
      alert('Please select a column to filter.');
      return;
    }
    if (!filter.selected.length) {
      alert('Please pick at least one value to keep.');
      return;
    }

    updateFile(id, (current) => ({
      ...current,
      filter: {
        ...current.filter,
        loading: true,
        message: 'Filtering data...'
      },
    }));

    try {
      const formData = new FormData();
      formData.append('csv_file', file);
      formData.append('column_name', filter.column);
      formData.append('selected_values', filter.selected.join('|||'));
      const data = await requestJson(`${backendUrl}/filter/upload/apply/`, {
        method: 'POST',
        body: formData,
      });

      const filteredFile = await downloadCsvAsFile(data.download_path, `filtered_file${id}.csv`);

      updateFile(id, (current) => ({
        ...current,
        file: filteredFile,
        fileName: filteredFile.name,
        filter: {
          ...current.filter,
          loading: false,
          message: data.message || 'Filter applied.',
          previewColumns: data.columns ?? [],
          previewRows: data.preview ?? [],
          downloadPath: data.download_path,
        },
      }));

      await loadColumns(id, filteredFile);
    } catch (error) {
      updateFile(id, (current) => ({
        ...current,
        filter: {
          ...current.filter,
          loading: false,
          message: `Error: ${error.message}`,
        },
      }));
    }
  };

  const handleGenerate = async (id) => {
    const fileState = files[id];
    const { base, value } = fileState.generate;
    if (!base || !value.trim()) {
      alert('Please select Writer Name or IPI and enter a value.');
      return;
    }

    updateFile(id, (current) => ({
      ...current,
      generate: {
        ...current.generate,
        loading: true,
        status: 'Generating CSV...'
      },
    }));

    try {
      const formData = new FormData();
      if (base === 'writerName') {
        formData.append('writerFullNames', value.trim());
      } else {
        formData.append('writerNameNumbers', value.trim());
      }

      const data = await requestJson(`${backendUrl}/fetch/`, {
        method: 'POST',
        body: formData,
      });

      const generatedFile = await downloadCsvAsFile(data.download_path, `generated_file${id}.csv`);

      updateFile(id, (current) => ({
        ...current,
        file: generatedFile,
        fileName: generatedFile.name,
        option: 'generate',
        generate: {
          ...current.generate,
          loading: false,
          status: `CSV created with ${data.total_rows ?? '?'} rows`,
          downloadPath: data.download_path,
        },
      }));

      await loadColumns(id, generatedFile);
    } catch (error) {
      updateFile(id, (current) => ({
        ...current,
        generate: {
          ...current.generate,
          loading: false,
          status: `Error: ${error.message}`,
        },
      }));
    }
  };

  const runComparison = async () => {
    const file1 = files[1];
    const file2 = files[2];

    if (!file1.file || !file2.file) {
      alert('Please load both CSV files before comparing.');
      return;
    }
    if (!file1.type || !file2.type) {
      alert('Please select the file type for both files.');
      return;
    }
    if (!file1.compareColumn || !file2.compareColumn) {
      alert('Please choose the comparison column for both files.');
      return;
    }

    setCompareState({
      loading: true,
      message: 'Comparing files... Please wait.',
      error: '',
      counts: null,
      previewColumns: [],
      previewRows: [],
      downloadPath: '',
    });

    try {
      const formData = new FormData();
      formData.append('file1', file1.file);
      formData.append('file2', file2.file);
      formData.append('type1', file1.type);
      formData.append('type2', file2.type);
      formData.append('col1', file1.compareColumn);
      formData.append('col2', file2.compareColumn);
      formData.append('display_col1', file1.displayColumns.join(','));
      formData.append('display_col2', file2.displayColumns.join(','));

      const data = await requestJson(`${backendUrl}/compare/`, {
        method: 'POST',
        body: formData,
      });

      setCompareState({
        loading: false,
        message: 'Comparison complete!',
        error: '',
        counts: {
          file1Unique: data.file1_unique_count,
          file2Unique: data.file2_unique_count,
          both: data.both_count,
        },
        previewColumns: data.columns ?? [],
        previewRows: data.data ?? [],
        downloadPath: data.download_path,
      });
    } catch (error) {
      setCompareState((prev) => ({
        ...prev,
        loading: false,
        message: '',
        error: error.message,
      }));
    }
  };

  const handleFetchMLC = async () => {
    if (!fetchState.value.trim()) {
      alert('Please enter a writer IPI or name to fetch.');
      return;
    }
    setFetchState((prev) => ({ ...prev, loading: true, message: 'Fetching data...' }));

    try {
      const formData = new FormData();
      if (fetchState.type === 'ipi') {
        formData.append('writerNameNumbers', fetchState.value.trim());
      } else {
        formData.append('writerFullNames', fetchState.value.trim());
      }

      const data = await requestJson(`${backendUrl}/fetch/`, {
        method: 'POST',
        body: formData,
      });

      setFetchState({
        type: fetchState.type,
        value: fetchState.value,
        loading: false,
        message: data.message || 'Fetched data successfully.',
        previewColumns: data.columns ?? [],
        previewRows: data.data ?? [],
        downloadPath: data.download_path,
      });
    } catch (error) {
      setFetchState((prev) => ({
        ...prev,
        loading: false,
        message: `Error: ${error.message}`,
      }));
    }
  };

  const runArtistSearch = async ({ type, value, saveCsv = 'false' }) => {
    const formData = new FormData();
    if (type === 'ipi') {
      formData.append('writerNameNumbers', value);
    } else {
      formData.append('writerFullNames', value);
    }
    formData.append('save_csv', saveCsv);
    return requestJson(`${backendUrl}/search/artist/`, {
      method: 'POST',
      body: formData,
    });
  };

  const handleArtistSearch = async () => {
    if (!artistSearchState.value.trim()) {
      alert('Please enter a writer IPI or name.');
      return;
    }
    setArtistSearchState((prev) => ({ ...prev, loading: true, error: '', result: null }));

    try {
      const data = await runArtistSearch({
        type: artistSearchState.type,
        value: artistSearchState.value.trim(),
        saveCsv: 'false',
      });

      setArtistSearchState((prev) => ({
        ...prev,
        loading: false,
        result: data,
      }));
    } catch (error) {
      setArtistSearchState((prev) => ({
        ...prev,
        loading: false,
        error: error.message,
      }));
    }
  };

  const handleFullCompare = async () => {
    if (!fullCompareState.ipi.trim() || !fullCompareState.name.trim()) {
      alert('Please enter both the Writer IPI and Writer Name.');
      return;
    }
    setFullCompareState((prev) => ({ ...prev, loading: true, error: '', result: null }));

    try {
      const formData = new FormData();
      formData.append('writerNameNumbers', fullCompareState.ipi.trim());
      formData.append('writerFullNames', fullCompareState.name.trim());
      const data = await requestJson(`${backendUrl}/fetch/fullcompare/`, {
        method: 'POST',
        body: formData,
      });
      setFullCompareState((prev) => ({ ...prev, loading: false, result: data }));
    } catch (error) {
      setFullCompareState((prev) => ({ ...prev, loading: false, error: error.message }));
    }
  };

  const handleSuggestionSearch = async () => {
    if (!suggestionsState.term.trim()) {
      alert('Please enter a writer name to search for suggestions.');
      return;
    }

    setSuggestionsState((prev) => ({
      ...prev,
      loading: true,
      error: '',
      suggestions: [],
      selected: [],
      results: [],
    }));

    try {
      const formData = new FormData();
      formData.append('searchTerm', suggestionsState.term.trim());
      const data = await requestJson(`${backendUrl}/search/writer/suggestions/`, {
        method: 'POST',
        body: formData,
      });

      const pulled = data.results ?? [];
      const enriched = [];
      for (const writerName of pulled) {
        try {
          const res = await runArtistSearch({ type: 'name', value: writerName, saveCsv: 'false' });
          enriched.push({ name: writerName, total: res.total ?? res.preview?.length ?? 0 });
        } catch {
          enriched.push({ name: writerName, total: '?' });
        }
      }

      setSuggestionsState((prev) => ({
        ...prev,
        loading: false,
        suggestions: enriched,
      }));
    } catch (error) {
      setSuggestionsState((prev) => ({
        ...prev,
        loading: false,
        error: error.message,
      }));
    }
  };

  const toggleSuggestionSelection = (name) => {
    setSuggestionsState((prev) => {
      const exists = prev.selected.includes(name);
      const selected = exists
        ? prev.selected.filter((item) => item !== name)
        : [...prev.selected, name];
      return { ...prev, selected };
    });
  };

  const fetchSelectedSuggestionWorks = async () => {
    if (!suggestionsState.selected.length) {
      alert('Select at least one writer from the list.');
      return;
    }
    setSuggestionsState((prev) => ({ ...prev, loadingSelections: true, results: [] }));

    const results = [];
    for (const name of suggestionsState.selected) {
      try {
        const data = await runArtistSearch({ type: 'name', value: name, saveCsv: 'true' });
        results.push({
          name,
          total: data.total ?? data.preview?.length ?? 0,
          downloadPath: data.download_path,
          columns: data.columns ?? [],
          rows: (data.preview ?? []).slice(0, 10),
        });
      } catch (error) {
        results.push({ name, error: error.message, columns: [], rows: [] });
      }
    }

    setSuggestionsState((prev) => ({
      ...prev,
      loadingSelections: false,
      results,
    }));
  };

  const comparisonDisabled = useMemo(() => {
    const file1 = files[1];
    const file2 = files[2];
    return !(
      file1.file &&
      file2.file &&
      file1.type &&
      file2.type &&
      file1.compareColumn &&
      file2.compareColumn
    );
  }, [files]);

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6 text-slate-900">
      <header className="space-y-1">
        <p className="text-sm uppercase tracking-wide text-slate-500">Audit Tool</p>
        <h1 className="text-3xl font-semibold text-blue-700">CSV Compare Dashboard</h1>
        <p className="text-sm text-slate-600">
          Modern React + Tailwind rewrite of the legacy interface. All features call the same FastAPI endpoints as the
          original tool.
        </p>
      </header>

      <FilePanel
        fileId={1}
        state={files[1]}
        onOptionChange={(value) => handleOptionChange(1, value)}
        onFileChange={(file) => handleFileUpload(1, file)}
        onTypeChange={(value) => updateFile(1, (current) => ({ ...current, type: value }))}
        onCompareColumnChange={(value) => updateFile(1, (current) => ({ ...current, compareColumn: value }))}
        onToggleDisplayColumn={(column) => toggleDisplayColumn(1, column)}
        onFilterColumnChange={(value) => updateFile(1, (current) => ({
          ...current,
          filter: { ...current.filter, column: value },
        }))}
        onFilterSearchChange={(value) => updateFile(1, (current) => ({
          ...current,
          filter: { ...current.filter, search: value },
        }))}
        onToggleFilterValue={(value) => updateFile(1, (current) => {
          const exists = current.filter.selected.includes(value);
          const selected = exists
            ? current.filter.selected.filter((v) => v !== value)
            : [...current.filter.selected, value];
          return {
            ...current,
            filter: { ...current.filter, selected },
          };
        })}
        onSelectAllFilterValues={(checked) => updateFile(1, (current) => ({
          ...current,
          filter: {
            ...current.filter,
            selected: checked ? current.filter.values : [],
          },
        }))}
        onLoadFilterValues={() => loadFilterValues(1)}
        onApplyFilter={() => applyFilter(1)}
        onGenerateBaseChange={(value) => updateFile(1, (current) => ({
          ...current,
          generate: { ...current.generate, base: value },
        }))}
        onGenerateValueChange={(value) => updateFile(1, (current) => ({
          ...current,
          generate: { ...current.generate, value },
        }))}
        onGenerate={() => handleGenerate(1)}
      />

      <FilePanel
        fileId={2}
        state={files[2]}
        onOptionChange={(value) => handleOptionChange(2, value)}
        onFileChange={(file) => handleFileUpload(2, file)}
        onTypeChange={(value) => updateFile(2, (current) => ({ ...current, type: value }))}
        onCompareColumnChange={(value) => updateFile(2, (current) => ({ ...current, compareColumn: value }))}
        onToggleDisplayColumn={(column) => toggleDisplayColumn(2, column)}
        onFilterColumnChange={(value) => updateFile(2, (current) => ({
          ...current,
          filter: { ...current.filter, column: value },
        }))}
        onFilterSearchChange={(value) => updateFile(2, (current) => ({
          ...current,
          filter: { ...current.filter, search: value },
        }))}
        onToggleFilterValue={(value) => updateFile(2, (current) => {
          const exists = current.filter.selected.includes(value);
          const selected = exists
            ? current.filter.selected.filter((v) => v !== value)
            : [...current.filter.selected, value];
          return {
            ...current,
            filter: { ...current.filter, selected },
          };
        })}
        onSelectAllFilterValues={(checked) => updateFile(2, (current) => ({
          ...current,
          filter: {
            ...current.filter,
            selected: checked ? current.filter.values : [],
          },
        }))}
        onLoadFilterValues={() => loadFilterValues(2)}
        onApplyFilter={() => applyFilter(2)}
        onGenerateBaseChange={(value) => updateFile(2, (current) => ({
          ...current,
          generate: { ...current.generate, base: value },
        }))}
        onGenerateValueChange={(value) => updateFile(2, (current) => ({
          ...current,
          generate: { ...current.generate, value },
        }))}
        onGenerate={() => handleGenerate(2)}
      />

      <SectionCard title="Compare Files">
        <div className="space-y-4">
          <button
            type="button"
            onClick={runComparison}
            disabled={compareState.loading || comparisonDisabled}
            className="w-full rounded-lg bg-blue-600 px-4 py-3 font-semibold text-white shadow-sm disabled:cursor-not-allowed disabled:bg-blue-300"
          >
            {compareState.loading ? 'Comparing…' : '🔍 Compare Files'}
          </button>

          {compareState.message && (
            <p className="text-sm font-semibold text-green-700">{compareState.message}</p>
          )}
          {compareState.error && (
            <p className="text-sm font-semibold text-red-600">{compareState.error}</p>
          )}

          {compareState.counts && (
            <div className="grid gap-3 rounded-lg border border-slate-200 p-4 text-sm">
              <p><strong>File 1 unique:</strong> {compareState.counts.file1Unique}</p>
              <p><strong>File 2 unique:</strong> {compareState.counts.file2Unique}</p>
              <p><strong>In both:</strong> {compareState.counts.both}</p>
              {compareState.downloadPath && (
                <button
                  type="button"
                  onClick={() => window.open(buildDownloadUrl(compareState.downloadPath), '_blank')}
                  className="mt-2 w-full rounded border border-blue-600 px-3 py-2 font-semibold text-blue-600 hover:bg-blue-50"
                >
                  ⬇️ Download CSV
                </button>
              )}
            </div>
          )}

          {!!compareState.previewRows.length && (
            <div>
              <h3 className="mb-2 text-base font-semibold text-slate-800">Preview</h3>
              <DataTable columns={compareState.previewColumns} rows={compareState.previewRows} />
            </div>
          )}
        </div>
      </SectionCard>

      <SectionCard title="Fetch MLC Data">
        <div className="grid gap-4">
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="text-sm font-semibold text-slate-600">
              Search Type
              <select
                className="mt-1 w-full rounded border border-slate-300 p-2"
                value={fetchState.type}
                onChange={(e) => setFetchState((prev) => ({ ...prev, type: e.target.value }))}
              >
                <option value="ipi">Writer IPI</option>
                <option value="name">Writer Name</option>
              </select>
            </label>
            <label className="text-sm font-semibold text-slate-600">
              Enter Value
              <input
                className="mt-1 w-full rounded border border-slate-300 p-2"
                placeholder="e.g. 00696252411 or PEDRO TORRUELLAS"
                value={fetchState.value}
                onChange={(e) => setFetchState((prev) => ({ ...prev, value: e.target.value }))}
              />
            </label>
          </div>
          <button
            type="button"
            onClick={handleFetchMLC}
            className="rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:bg-blue-300"
            disabled={fetchState.loading}
          >
            {fetchState.loading ? 'Fetching…' : '🪶 Fetch JSON & Convert'}
          </button>
          {fetchState.message && <p className="text-sm text-slate-600">{fetchState.message}</p>}
          {fetchState.downloadPath && (
            <a
              className="text-sm font-semibold text-blue-600"
              href={buildDownloadUrl(fetchState.downloadPath)}
              target="_blank"
              rel="noreferrer"
            >
              ⬇️ Download CSV
            </a>
          )}
          {!!fetchState.previewRows.length && (
            <DataTable columns={fetchState.previewColumns} rows={fetchState.previewRows} />
          )}
        </div>
      </SectionCard>

      <SectionCard title="Find Writer Suggestions">
        <div className="space-y-4">
          <div className="grid gap-2 sm:grid-cols-2">
            <input
              className="rounded border border-slate-300 p-2"
              placeholder="e.g. 'frn'"
              value={suggestionsState.term}
              onChange={(e) => setSuggestionsState((prev) => ({ ...prev, term: e.target.value }))}
            />
            <button
              type="button"
              onClick={handleSuggestionSearch}
              className="rounded bg-green-600 px-4 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:bg-green-300"
              disabled={suggestionsState.loading}
            >
              {suggestionsState.loading ? 'Searching…' : '🔍 Get Writer Suggestions'}
            </button>
          </div>

          {suggestionsState.error && (
            <p className="text-sm text-red-600">{suggestionsState.error}</p>
          )}

          {!!suggestionsState.suggestions.length && (
            <div className="rounded border border-slate-200 p-3">
              <div className="flex items-center justify-between text-sm font-semibold">
                <span>Suggestions ({suggestionsState.suggestions.length})</span>
                <span>Selected: {suggestionsState.selected.length}</span>
              </div>
              <div className="mt-3 max-h-60 space-y-2 overflow-auto text-sm">
                {suggestionsState.suggestions.map((suggestion) => (
                  <label key={suggestion.name} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={suggestionsState.selected.includes(suggestion.name)}
                      onChange={() => toggleSuggestionSelection(suggestion.name)}
                    />
                    <span>
                      🎵 {suggestion.name} — <strong>{suggestion.total}</strong> works
                    </span>
                  </label>
                ))}
              </div>
              <button
                type="button"
                onClick={fetchSelectedSuggestionWorks}
                className="mt-3 w-full rounded border border-blue-600 px-3 py-2 text-sm font-semibold text-blue-600 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={suggestionsState.loadingSelections}
              >
                {suggestionsState.loadingSelections ? 'Fetching…' : '🔍 Fetch Selected Works'}
              </button>
            </div>
          )}

          {!!suggestionsState.results.length && (
            <div className="space-y-4">
              {suggestionsState.results.map((result) => (
                <div key={result.name} className="rounded border border-slate-200 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold">{result.name}</p>
                      <p className="text-sm text-slate-600">Total works: {result.total ?? '—'}</p>
                    </div>
                    {result.downloadPath && (
                      <a
                        href={buildDownloadUrl(result.downloadPath)}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded border border-blue-600 px-3 py-1 text-sm font-semibold text-blue-600"
                      >
                        ⬇️ Download CSV
                      </a>
                    )}
                  </div>
                  {result.error && (
                    <p className="text-sm text-red-600">{result.error}</p>
                  )}
                  {!!result.rows?.length && (
                    <div className="mt-2">
                      <p className="text-sm text-slate-600">Showing first 10 rows</p>
                      <DataTable columns={result.columns} rows={result.rows} />
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </SectionCard>

      <SectionCard title="Search Artist Works">
        <div className="grid gap-4">
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="text-sm font-semibold text-slate-600">
              Search Type
              <select
                className="mt-1 w-full rounded border border-slate-300 p-2"
                value={artistSearchState.type}
                onChange={(e) => setArtistSearchState((prev) => ({ ...prev, type: e.target.value }))}
              >
                <option value="ipi">Writer IPI</option>
                <option value="name">Writer Name</option>
              </select>
            </label>
            <label className="text-sm font-semibold text-slate-600">
              Enter Value
              <input
                className="mt-1 w-full rounded border border-slate-300 p-2"
                placeholder="e.g. 00696252411"
                value={artistSearchState.value}
                onChange={(e) => setArtistSearchState((prev) => ({ ...prev, value: e.target.value }))}
              />
            </label>
          </div>
          <button
            type="button"
            onClick={handleArtistSearch}
            className="rounded bg-blue-600 px-4 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:bg-blue-300"
            disabled={artistSearchState.loading}
          >
            {artistSearchState.loading ? 'Searching…' : '🔍 Search Works'}
          </button>
          {artistSearchState.error && (
            <p className="text-sm text-red-600">{artistSearchState.error}</p>
          )}
          {artistSearchState.result && (
            <div className="space-y-3 text-sm">
              <p className="text-slate-700">{artistSearchState.result.message}</p>
              <p>Total Works: {artistSearchState.result.total}</p>
              {artistSearchState.result.download_path && (
                <a
                  className="text-blue-600"
                  target="_blank"
                  rel="noreferrer"
                  href={buildDownloadUrl(artistSearchState.result.download_path)}
                >
                  ⬇️ Download Full CSV
                </a>
              )}
              {!!artistSearchState.result.preview?.length && (
                <DataTable
                  columns={artistSearchState.result.columns}
                  rows={artistSearchState.result.preview}
                />
              )}
            </div>
          )}
        </div>
      </SectionCard>

      <SectionCard title="Compare IPI vs Name (Counts + Diff)">
        <div className="space-y-4">
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="text-sm font-semibold text-slate-600">
              Writer IPI
              <input
                className="mt-1 w-full rounded border border-slate-300 p-2"
                placeholder="e.g. 00696252411"
                value={fullCompareState.ipi}
                onChange={(e) => setFullCompareState((prev) => ({ ...prev, ipi: e.target.value }))}
              />
            </label>
            <label className="text-sm font-semibold text-slate-600">
              Writer Name
              <input
                className="mt-1 w-full rounded border border-slate-300 p-2"
                placeholder="e.g. PEDRO TORRUELLAS"
                value={fullCompareState.name}
                onChange={(e) => setFullCompareState((prev) => ({ ...prev, name: e.target.value }))}
              />
            </label>
          </div>
          <button
            type="button"
            onClick={handleFullCompare}
            className="rounded bg-blue-600 px-4 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:bg-blue-300"
            disabled={fullCompareState.loading}
          >
            {fullCompareState.loading ? 'Comparing…' : '🔢 Run Full Compare'}
          </button>
          {fullCompareState.error && (
            <p className="text-sm text-red-600">{fullCompareState.error}</p>
          )}
          {fullCompareState.result && (
            <div className="space-y-2 text-sm">
              <p><strong>Writer IPI:</strong> {fullCompareState.result.writerNameNumbers}</p>
              <p><strong>Writer Name:</strong> {fullCompareState.result.writerFullNames}</p>
              <p><strong>Total IPI Works:</strong> {fullCompareState.result.total_ipi}</p>
              <p><strong>Total Name Works:</strong> {fullCompareState.result.total_name}</p>
              <p><strong>In Both:</strong> {fullCompareState.result.in_both_count}</p>
              <p><strong>Only in IPI:</strong> {fullCompareState.result.only_in_ipi_count}</p>
              <p><strong>Only in Name:</strong> {fullCompareState.result.only_in_name_count}</p>
              <details className="rounded border border-slate-200 p-2" open>
                <summary className="cursor-pointer font-semibold">Only in IPI</summary>
                <pre className="mt-2 overflow-auto whitespace-pre-wrap text-xs text-slate-600">
                  {(fullCompareState.result.only_in_ipi || []).join('\n') || '—'}
                </pre>
              </details>
              <details className="rounded border border-slate-200 p-2" open>
                <summary className="cursor-pointer font-semibold">Only in Name</summary>
                <pre className="mt-2 overflow-auto whitespace-pre-wrap text-xs text-slate-600">
                  {(fullCompareState.result.only_in_name || []).join('\n') || '—'}
                </pre>
              </details>
              <div className="flex flex-wrap gap-3 text-blue-600">
                {fullCompareState.result.ipi_csv && (
                  <a
                    className="text-sm font-semibold"
                    href={buildDownloadUrl(`/download/${fullCompareState.result.ipi_csv}`)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    ⬇️ Download IPI CSV
                  </a>
                )}
                {fullCompareState.result.name_csv && (
                  <a
                    className="text-sm font-semibold"
                    href={buildDownloadUrl(`/download/${fullCompareState.result.name_csv}`)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    ⬇️ Download Name CSV
                  </a>
                )}
              </div>
            </div>
          )}
        </div>
      </SectionCard>
    </div>
  );
}

function FilePanel({
  fileId,
  state,
  onOptionChange,
  onFileChange,
  onTypeChange,
  onCompareColumnChange,
  onToggleDisplayColumn,
  onFilterColumnChange,
  onFilterSearchChange,
  onToggleFilterValue,
  onSelectAllFilterValues,
  onLoadFilterValues,
  onApplyFilter,
  onGenerateBaseChange,
  onGenerateValueChange,
  onGenerate,
}) {
  const filteredValues = useMemo(() => {
    if (!state.filter.search) return state.filter.values;
    const term = state.filter.search.toLowerCase();
    return state.filter.values.filter((value) =>
      formatCellValue(value).toLowerCase().includes(term),
    );
  }, [state.filter.search, state.filter.values]);

  return (
    <SectionCard title={`File ${fileId}`}>
      <div className="space-y-5">
        <div>
          <label className="text-sm font-semibold text-slate-600">Choose Option</label>
          <select
            className="mt-1 w-full rounded border border-slate-300 p-2"
            value={state.option}
            onChange={(e) => onOptionChange(e.target.value)}
          >
            <option value="">-- Select --</option>
            <option value="upload">Upload CSV</option>
            <option value="generate">Generate CSV</option>
          </select>
        </div>

        {state.option === 'upload' && (
          <div className="space-y-3">
            <div>
              <label className="text-sm font-semibold text-slate-600">Select CSV File {fileId}</label>
              <input
                type="file"
                accept=".csv"
                className="mt-1 w-full rounded border border-slate-300 p-2"
                onChange={(e) => onFileChange(e.target.files?.[0] || null)}
              />
              {state.fileName && (
                <p className="text-xs text-slate-500">Loaded: {state.fileName}</p>
              )}
            </div>

            {state.columns.length > 0 && (
              <div className="rounded border border-dashed border-slate-300 p-3">
                <div className="grid gap-2 sm:grid-cols-2">
                  <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Filter Column
                    <select
                      className="mt-1 w-full rounded border border-slate-300 p-2 text-sm"
                      value={state.filter.column}
                      onChange={(e) => onFilterColumnChange(e.target.value)}
                    >
                      {state.columns.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="flex items-end gap-2">
                    <button
                      type="button"
                      onClick={onLoadFilterValues}
                      className="w-full rounded bg-blue-600 px-3 py-2 text-sm font-semibold text-white"
                      disabled={state.filter.loading}
                    >
                      {state.filter.loading ? 'Loading…' : 'Load Values'}
                    </button>
                    <button
                      type="button"
                      onClick={onApplyFilter}
                      className="w-full rounded bg-emerald-600 px-3 py-2 text-sm font-semibold text-white"
                      disabled={state.filter.loading || !state.filter.selected.length}
                    >
                      Apply
                    </button>
                  </div>
                </div>

                {state.filter.values.length > 0 && (
                  <div className="mt-3 space-y-2">
                    <input
                      className="w-full rounded border border-slate-300 p-2 text-sm"
                      placeholder="Search values..."
                      value={state.filter.search}
                      onChange={(e) => onFilterSearchChange(e.target.value)}
                    />
                    <div className="flex gap-2 text-xs">
                      <button
                        type="button"
                        className="flex-1 rounded border border-emerald-600 px-2 py-1 font-semibold text-emerald-600"
                        onClick={() => onSelectAllFilterValues(true)}
                      >
                        Select All
                      </button>
                      <button
                        type="button"
                        className="flex-1 rounded border border-rose-600 px-2 py-1 font-semibold text-rose-600"
                        onClick={() => onSelectAllFilterValues(false)}
                      >
                        Clear All
                      </button>
                    </div>
                    <div className="max-h-48 space-y-1 overflow-auto rounded border border-slate-200 p-2 text-sm">
                      {filteredValues.map((value) => (
                        <label key={`${value}`} className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            checked={state.filter.selected.includes(value)}
                            onChange={() => onToggleFilterValue(value)}
                          />
                          <span>{formatCellValue(value)}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                )}

                {state.filter.message && (
                  <p className="mt-3 text-xs text-slate-600">{state.filter.message}</p>
                )}

                {!!state.filter.previewRows.length && (
                  <div className="mt-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">Filter Preview</p>
                    <DataTable
                      columns={state.filter.previewColumns}
                      rows={state.filter.previewRows}
                    />
                    {state.filter.downloadPath && (
                      <a
                        className="text-xs font-semibold text-blue-600"
                        href={buildDownloadUrl(state.filter.downloadPath)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        ⬇️ Download filtered CSV
                      </a>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {state.option === 'generate' && (
          <div className="space-y-3 rounded border border-slate-200 p-3">
            <p className="text-sm font-semibold">Generate CSV</p>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  name={`file${fileId}-generate`}
                  value="writerName"
                  checked={state.generate.base === 'writerName'}
                  onChange={(e) => onGenerateBaseChange(e.target.value)}
                />
                Writer Name
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  name={`file${fileId}-generate`}
                  value="ipiNumber"
                  checked={state.generate.base === 'ipiNumber'}
                  onChange={(e) => onGenerateBaseChange(e.target.value)}
                />
                IPI Number
              </label>
            </div>
            <input
              className="w-full rounded border border-slate-300 p-2"
              placeholder="Enter value"
              value={state.generate.value}
              onChange={(e) => onGenerateValueChange(e.target.value)}
            />
            <button
              type="button"
              onClick={onGenerate}
              className="w-full rounded bg-blue-600 px-3 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:bg-blue-300"
              disabled={state.generate.loading}
            >
              {state.generate.loading ? 'Generating…' : '🪶 Generate CSV'}
            </button>
            {state.generate.status && (
              <p className="text-xs text-slate-600">{state.generate.status}</p>
            )}
            {state.generate.downloadPath && (
              <a
                className="text-xs font-semibold text-blue-600"
                href={buildDownloadUrl(state.generate.downloadPath)}
                target="_blank"
                rel="noreferrer"
              >
                ⬇️ Download generated CSV
              </a>
            )}
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm font-semibold text-slate-600">
            File Type
            <select
              className="mt-1 w-full rounded border border-slate-300 p-2"
              value={state.type}
              onChange={(e) => onTypeChange(e.target.value)}
            >
              <option value="">Select Type</option>
              {fileTypes.map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
          </label>

          <label className="text-sm font-semibold text-slate-600">
            Column to Compare
            <select
              className="mt-1 w-full rounded border border-slate-300 p-2"
              value={state.compareColumn}
              onChange={(e) => onCompareColumnChange(e.target.value)}
              disabled={!state.columns.length}
            >
              {state.columns.map((col) => (
                <option key={col} value={col}>
                  {col}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div>
          <p className="text-sm font-semibold text-slate-600">Columns to Include in Output</p>
          {state.columnLoading && <p className="text-xs text-slate-500">Loading columns…</p>}
          {!state.columns.length && !state.columnLoading && (
            <p className="text-xs text-slate-500">Upload or generate a CSV to load the columns.</p>
          )}
          {!!state.columns.length && (
            <div className="mt-2 max-h-40 space-y-1 overflow-auto rounded border border-slate-200 p-2 text-sm">
              {state.columns.map((col) => (
                <label key={col} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={state.displayColumns.includes(col)}
                    onChange={() => onToggleDisplayColumn(col)}
                  />
                  <span>{col}</span>
                </label>
              ))}
            </div>
          )}
        </div>

        {state.statusMessage && (
          <p className="text-xs text-slate-600">{state.statusMessage}</p>
        )}
      </div>
    </SectionCard>
  );
}

function SectionCard({ title, children }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-4 text-xl font-semibold text-slate-800">{title}</h2>
      {children}
    </section>
  );
}

function DataTable({ columns, rows }) {
  if (!columns?.length || !rows?.length) return null;
  return (
    <div className="overflow-auto rounded-lg border border-slate-200">
      <table className="min-w-full text-left text-sm">
        <thead className="bg-blue-600 text-white">
          <tr>
            {columns.map((col) => (
              <th key={col} className="px-3 py-2 font-semibold">
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, idx) => (
            <tr key={idx} className={idx % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
              {columns.map((col) => (
                <td key={col} className="px-3 py-2">
                  {formatCellValue(row[col])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default App;
