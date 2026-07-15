// Narrow, machine-readable QCDLoop adapter for AutoBCJ-MinReplay.
//
// This helper intentionally supports real masses and real invariants only.  That
// covers the massless pure-Yang--Mills masters in this repository while keeping
// the ABI boundary small.  QCDLoop itself performs the Feynman +i0 analytic
// continuation and returns coefficients in the order eps^0, eps^-1, eps^-2.

#include <qcdloop/qcdloop.h>

#include <quadmath.h>

#include <complex>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

std::vector<std::string> split_csv(const std::string &value) {
  std::vector<std::string> fields;
  if (value.empty() || value == "-") {
    return fields;
  }
  std::stringstream stream(value);
  std::string field;
  while (std::getline(stream, field, ',')) {
    if (field.empty()) {
      throw std::runtime_error("empty CSV field");
    }
    fields.push_back(field);
  }
  return fields;
}

void check_arity(const std::string &topology, std::size_t masses,
                 std::size_t invariants) {
  std::size_t expected_masses = 0;
  std::size_t expected_invariants = 0;
  if (topology == "tadpole") {
    expected_masses = 1;
  } else if (topology == "bubble") {
    expected_masses = 2;
    expected_invariants = 1;
  } else if (topology == "triangle") {
    expected_masses = 3;
    expected_invariants = 3;
  } else if (topology == "box") {
    expected_masses = 4;
    expected_invariants = 6;
  } else {
    throw std::runtime_error("unsupported topology: " + topology);
  }
  if (masses != expected_masses || invariants != expected_invariants) {
    std::ostringstream message;
    message << topology << " expects " << expected_masses << " masses and "
            << expected_invariants << " invariants; received " << masses
            << " and " << invariants;
    throw std::runtime_error(message.str());
  }
}

std::string format_quad(ql::qdouble value) {
  char buffer[160];
  const int written = quadmath_snprintf(buffer, sizeof(buffer), "%.36Qe", value);
  if (written < 0 || static_cast<std::size_t>(written) >= sizeof(buffer)) {
    throw std::runtime_error("quadmath_snprintf failed");
  }
  return std::string(buffer);
}

void emit_header(const std::string &precision, const std::string &topology) {
  std::cout << "{\"schema_version\":1,\"backend\":\"QCDLoop\","
            << "\"version\":\"2.1.0\","
            << "\"normalization\":\"qcdloop_native_rGamma_divided\","
            << "\"coefficient_order\":[\"epsilon^0\",\"epsilon^-1\","
               "\"epsilon^-2\"],"
            << "\"precision\":\"" << precision << "\","
            << "\"topology\":\"" << topology << "\","
            << "\"coefficients\":{";
}

void evaluate_double(const std::string &topology, const std::string &mu2_raw,
                     const std::vector<std::string> &mass_fields,
                     const std::vector<std::string> &invariant_fields) {
  const double mu2 = std::stod(mu2_raw);
  std::vector<double> masses;
  std::vector<double> invariants;
  for (const auto &field : mass_fields) {
    masses.push_back(std::stod(field));
  }
  for (const auto &field : invariant_fields) {
    invariants.push_back(std::stod(field));
  }
  std::vector<ql::complex> result(3);
  ql::QCDLoop<ql::complex, double, double> evaluator;
  evaluator.integral(result, mu2, masses, invariants);

  emit_header("double", topology);
  const int powers[3] = {0, -1, -2};
  std::cout << std::scientific << std::setprecision(17);
  for (int index = 0; index < 3; ++index) {
    if (index != 0) {
      std::cout << ',';
    }
    std::cout << '\"' << powers[index] << "\":{\"real\":\""
              << result[index].real() << "\",\"imag\":\""
              << result[index].imag() << "\"}";
  }
  std::cout << "}}\n";
}

void evaluate_quadruple(const std::string &topology,
                        const std::string &mu2_raw,
                        const std::vector<std::string> &mass_fields,
                        const std::vector<std::string> &invariant_fields) {
  const ql::qdouble mu2 = strtoflt128(mu2_raw.c_str(), nullptr);
  std::vector<ql::qdouble> masses;
  std::vector<ql::qdouble> invariants;
  for (const auto &field : mass_fields) {
    masses.push_back(strtoflt128(field.c_str(), nullptr));
  }
  for (const auto &field : invariant_fields) {
    invariants.push_back(strtoflt128(field.c_str(), nullptr));
  }
  std::vector<ql::qcomplex> result(3);
  ql::QCDLoop<ql::qcomplex, ql::qdouble, ql::qdouble> evaluator;
  evaluator.integral(result, mu2, masses, invariants);

  emit_header("quadruple", topology);
  const int powers[3] = {0, -1, -2};
  for (int index = 0; index < 3; ++index) {
    if (index != 0) {
      std::cout << ',';
    }
    std::cout << '\"' << powers[index] << "\":{\"real\":\""
              << format_quad(crealq(result[index])) << "\",\"imag\":\""
              << format_quad(cimagq(result[index])) << "\"}";
  }
  std::cout << "}}\n";
}

} // namespace

int main(int argc, char **argv) {
  if (argc != 6) {
    std::cerr << "usage: qcdloop_eval PRECISION TOPOLOGY MU2 MASS_CSV "
                 "INVARIANT_CSV\n";
    return 64;
  }

  try {
    const std::string precision(argv[1]);
    const std::string topology(argv[2]);
    const std::vector<std::string> masses = split_csv(argv[4]);
    const std::vector<std::string> invariants = split_csv(argv[5]);
    check_arity(topology, masses.size(), invariants.size());

    // QCDLoop prints a splash screen on the first evaluation.  Capture only
    // that human-facing output so stdout remains a single JSON document.
    std::ostringstream splash;
    std::streambuf *original = std::cout.rdbuf(splash.rdbuf());
    try {
      if (precision == "double") {
        evaluate_double(topology, argv[3], masses, invariants);
      } else if (precision == "quadruple") {
        evaluate_quadruple(topology, argv[3], masses, invariants);
      } else {
        throw std::runtime_error("precision must be double or quadruple");
      }
    } catch (...) {
      std::cout.rdbuf(original);
      throw;
    }
    const std::string machine_output = splash.str();
    std::cout.rdbuf(original);

    // The final line is the JSON emitted after QCDLoop's splash.  ANSI splash
    // lines cannot be mistaken for it because the document begins with '{'.
    const std::size_t marker = machine_output.rfind("{\"schema_version\"");
    if (marker == std::string::npos) {
      throw std::runtime_error("adapter did not emit a JSON document");
    }
    std::cout << machine_output.substr(marker);
    return 0;
  } catch (const std::exception &error) {
    std::cerr << "qcdloop_eval: " << error.what() << '\n';
    return 2;
  }
}
