/**
 * Google Apps Script — Live City-Wise Google Sheets Sync for Patient Accommodations
 *
 * Setup Instructions:
 * 1. Open a new or existing spreadsheet at https://sheets.google.com
 * 2. Click Extensions > Apps Script.
 * 3. Delete any default code and paste this entire file.
 * 4. Click Save.
 * 5. Click Deploy > New deployment > Select type: "Web app":
 *    - Description: "Patient Accommodation City-Wise Sync"
 *    - Execute as: "Me"
 *    - Who has access: "Anyone"
 * 6. Click Deploy, authorize access, and copy the Web app URL.
 * 7. Add it to AccomodationScraper/.env:
 *    SHEETS_WEBHOOK_URL="https://script.google.com/macros/s/.../exec"
 */

function doGet(e) {
  try {
    var action = (e && e.parameter && e.parameter.action) ? String(e.parameter.action).toLowerCase() : "";
    if (action === "inspect") {
      var ss = SpreadsheetApp.getActiveSpreadsheet();
      var sheets = ss.getSheets();
      var summary = [];
      for (var i = 0; i < sheets.length; i++) {
        var sh = sheets[i];
        var lastRow = sh.getLastRow();
        var lastCol = sh.getLastColumn();
        var headers = (lastRow > 0 && lastCol > 0) ? sh.getRange(1, 1, 1, lastCol).getValues()[0] : [];
        summary.push({
          name: sh.getName(),
          row_count: Math.max(0, lastRow - 1),
          col_count: lastCol,
          headers: headers
        });
      }
      return ContentService.createTextOutput(JSON.stringify({
        status: "ok",
        spreadsheet_name: ss.getName(),
        sheet_count: summary.length,
        sheets: summary
      })).setMimeType(ContentService.MimeType.JSON);
    }

    return ContentService.createTextOutput(JSON.stringify({
      status: "ok",
      message: "Patient Accommodation Sync Webhook is active. Use ?action=inspect to list sheets."
    })).setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({
      status: "error",
      message: err.toString()
    })).setMimeType(ContentService.MimeType.JSON);
  }
}

function sanitizeSheetName_(name) {
  return String(name || "Other")
    .replace(/[\\\/\?\*\[\]:]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .substring(0, 31) || "Other";
}

function writeSheet_(ss, sheetName, headers, rows, headerColor) {
  var safeName = sanitizeSheetName_(sheetName);
  var sheet = ss.getSheetByName(safeName);
  if (!sheet) {
    sheet = ss.insertSheet(safeName);
  }
  sheet.clear();

  var allRows = [headers].concat(rows || []);
  if (allRows.length > 0 && allRows[0].length > 0) {
    var numCols = allRows[0].length;
    sheet.getRange(1, 1, allRows.length, numCols).setValues(allRows);
    var headerRange = sheet.getRange(1, 1, 1, numCols);
    headerRange.setBackground(headerColor || "#1F4E78");
    headerRange.setFontColor("#FFFFFF");
    headerRange.setFontWeight("bold");
    sheet.setFrozenRows(1);
    sheet.autoResizeColumns(1, Math.min(numCols, 8));
  }
  return sheet;
}

function doPost(e) {
  try {
    var data = JSON.parse(e.postData.contents);
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var headers = data.headers || [
      "category", "subcategory", "name", "cost_tier", "price_band",
      "who_can_stay", "condition_focus", "documents_required", "address",
      "city", "state", "district", "pincode", "lat", "lon",
      "nearby_hospital", "distance_km", "phone_org", "website",
      "data_origin", "source_tier", "source_url", "last_verified_at", "status"
    ];

    var allSheetName = data.all_sheet_name || "All Accommodations";
    if (data.all_rows) {
      writeSheet_(ss, allSheetName, headers, data.all_rows, "#1F4E78");
    }

    if (data.summary_headers && data.summary_rows) {
      writeSheet_(ss, "City Summary", data.summary_headers, data.summary_rows, "#1F4E78");
    }

    var cityCount = 0;
    if (data.split_by_city && data.city_sheets) {
      var cities = Object.keys(data.city_sheets);
      for (var i = 0; i < cities.length; i++) {
        var city = cities[i];
        writeSheet_(ss, city, headers, data.city_sheets[city], "#2E6B9E");
        cityCount++;
      }
    }

    if (data.summary_rows) {
      var summarySheet = ss.getSheetByName("City Summary");
      if (summarySheet) {
        ss.setActiveSheet(summarySheet);
        ss.moveActiveSheet(1);
      }
    }
    if (data.all_rows) {
      var master = ss.getSheetByName(sanitizeSheetName_(allSheetName));
      if (master) {
        ss.setActiveSheet(master);
        ss.moveActiveSheet(1);
      }
    }

    SpreadsheetApp.flush();

    return ContentService.createTextOutput(JSON.stringify({
      status: "success",
      total_rows: data.all_rows ? data.all_rows.length : 0,
      city_sheets_updated: cityCount,
      timestamp: new Date().toISOString()
    })).setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({
      status: "error",
      message: err.toString()
    })).setMimeType(ContentService.MimeType.JSON);
  }
}
