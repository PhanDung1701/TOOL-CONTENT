import hashlib
import os
from typing import Dict, List, Set

class AntiRepetitionEngine:
    def __init__(self):
        # Maps project_id -> Set of used asset external IDs
        self._used_external_ids: Dict[str, Set[str]] = {}
        # Maps project_id -> Set of used file hashes
        self._used_file_hashes: Dict[str, Set[str]] = {}
        # Maps project_id -> List of recent selected keywords/tags
        self._recent_scene_concepts: Dict[str, List[str]] = {}

    def reset_project(self, project_id: str):
        self._used_external_ids[project_id] = set()
        self._used_file_hashes[project_id] = set()
        self._recent_scene_concepts[project_id] = []

    def compute_file_hash(self, file_path: str) -> str:
        if not os.path.exists(file_path):
            return ""
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()

    def register_used_asset(self, project_id: str, external_id: str, file_path: str = None, concept: str = None):
        if project_id not in self._used_external_ids:
            self._used_external_ids[project_id] = set()
        self._used_external_ids[project_id].add(str(external_id))

        if file_path and os.path.exists(file_path):
            fhash = self.compute_file_hash(file_path)
            if project_id not in self._used_file_hashes:
                self._used_file_hashes[project_id] = set()
            self._used_file_hashes[project_id].add(fhash)

        if concept:
            if project_id not in self._recent_scene_concepts:
                self._recent_scene_concepts[project_id] = []
            self._recent_scene_concepts[project_id].append(concept)

    def calculate_repetition_penalty(self, project_id: str, candidate_id: str, file_hash: str = None) -> float:
        """
        Returns penalty score (0.0 to 1.0) to subtract from match score.
        If identical asset already used, severe penalty 0.95.
        """
        penalty = 0.0
        used_ids = self._used_external_ids.get(project_id, set())
        if str(candidate_id) in used_ids:
            penalty += 0.85

        if file_hash:
            used_hashes = self._used_file_hashes.get(project_id, set())
            if file_hash in used_hashes:
                penalty += 0.95

        return min(penalty, 1.0)

anti_repetition_engine = AntiRepetitionEngine()

