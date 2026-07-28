export default function InvoiceResults({ invoice }) {
  const { vendor, date, table } = normalize(invoice);

  return (
    <div className="results-card">
      <div className="invoice-meta">
        <MetaItem label="Seller" value={vendor} />
        <MetaItem label="Date" value={date} />
      </div>

      <h2>Products</h2>
      {table.rows.length === 0 ? (
        <p className="empty">No product line items were detected.</p>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {table.headers.map((header, index) => (
                  <th key={index}>{header || `Column ${index + 1}`}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((cell, cellIndex) => (
                    <td key={cellIndex}>{cell || "-"}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function MetaItem({ label, value }) {
  return (
    <div className="meta-item">
      <span className="meta-label">{label}</span>
      <span className="meta-value">{value ?? "—"}</span>
    </div>
  );
}

function normalize(invoice) {
  return {
    vendor: invoice.vendor,
    date: invoice.date,
    table: invoice.table ?? { headers: [], rows: [] },
  };
}
