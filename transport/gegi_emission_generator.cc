// Serial remage generator for prompt, correlated Co-60 emission leaves.
#include "RMGDefaultCli.hh"
#include "RMGManager.hh"
#include "RMGUserInit.hh"
#include "RMGVGenerator.hh"
#include "G4Event.hh"
#include "G4IonTable.hh"
#include "G4ParticleTable.hh"
#include "G4PrimaryParticle.hh"
#include "G4PrimaryVertex.hh"
#include "G4SystemOfUnits.hh"
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>

namespace {
class Emissions final : public RMGVGenerator {
  std::ifstream data{"emissions.dat"};

public:
  Emissions() : RMGVGenerator("GeGI correlated decay leaves") {}
  void SetParticlePosition(G4ThreeVector) override {
    throw std::runtime_error("The emission table specifies the entire source vertex");
  }
  void GeneratePrimaries(G4Event* event) override {
    int id, count;
    double x, y, z, time;
    if (!(data >> id >> count >> x >> y >> z >> time) || id != event->GetEventID()
        || (count != 4 && count != 5))
      throw std::runtime_error("Invalid Co-60 emission row or event order");
    auto vertex = std::make_unique<G4PrimaryVertex>(x*mm, y*mm, z*mm, time*ns);
    for (int i = 0; i < count; ++i) {
      int pdg;
      double energy, px, py, pz;
      if (!(data >> pdg >> energy >> px >> py >> pz) || energy < 0)
        throw std::runtime_error("Incomplete emission momentum");
      auto* definition = pdg == 1000280600 ? G4IonTable::GetIonTable()->GetIon(28, 60, 0.)
                                           : G4ParticleTable::GetParticleTable()->FindParticle(pdg);
      if (!definition) throw std::runtime_error("Unknown decay product");
      const G4ThreeVector p(px, py, pz);
      if (energy > 0 && !p.mag2()) throw std::runtime_error("Missing emission direction");
      auto particle = std::make_unique<G4PrimaryParticle>(definition);
      particle->SetKineticEnergy(energy*MeV);
      particle->SetMomentumDirection(p.mag2() ? p.unit() : G4ThreeVector(1, 0, 0));
      vertex->SetPrimary(particle.release());
    }
    event->AddPrimaryVertex(vertex.release());
  }
};

class EmissionCli final : public RMGDefaultCli {
  void SetupRuntime(RMGManager& manager) override {
    RMGDefaultCli::SetupRuntime(manager);
    manager.GetUserInit()->SetUserGenerator<Emissions>();
  }
};
}  // namespace

int main(int argc, char** argv) {
  try {
    EmissionCli app;
    app.ParseCliArgs(argc, argv);
    app.SetupLoggingAndIpc();
    return app.RunSimulation(argc, argv);
  } catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
  }
}
