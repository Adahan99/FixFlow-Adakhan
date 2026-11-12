"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Send, Upload, X, AlertCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { RequestPriority } from "@/lib/types";

interface Category {
  id: string;
  name: string;
  standard_duration_minutes: number;
}

interface Property {
  id: string;
  name: string;
  address: string;
}

interface Asset {
  id: string;
  property_id: string;
  name: string;
  code: string;
}

export default function NewServiceRequestPage() {
  const router = useRouter();

  const [categories, setCategories] = useState<Category[]>([]);
  const [properties, setProperties] = useState<Property[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [propertyId, setPropertyId] = useState("");
  const [assetId, setAssetId] = useState("");
  const [priority, setPriority] = useState<RequestPriority>("NORMAL");
  const [desiredStart, setDesiredStart] = useState("");
  const [desiredEnd, setDesiredEnd] = useState("");

  const [images, setImages] = useState<File[]>([]);
  const [imagePreviews, setImagePreviews] = useState<string[]>([]);

  const [loading, setLoading] = useState(false);
  const [fetching, setFetching] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiRequest<Category[]>("/categories").catch(() => []),
      apiRequest<Property[]>("/properties").catch(() => []),
      apiRequest<Asset[]>("/assets").catch(() => []),
    ])
      .then(([cats, props, asts]) => {
        setCategories(cats || []);
        setProperties(props || []);
        setAssets(asts || []);
        if (cats && cats.length > 0) setCategoryId(cats[0].id);
        if (props && props.length > 0) setPropertyId(props[0].id);
      })
      .finally(() => setFetching(false));
  }, []);

  const handleImageChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files) return;
    const selectedFiles = Array.from(e.target.files);
    if (images.length + selectedFiles.length > 3) {
      setError("You can upload a maximum of 3 images (REQ-01)");
      return;
    }

    const newFiles = [...images, ...selectedFiles].slice(0, 3);
    setImages(newFiles);

    const previews = newFiles.map((file) => URL.createObjectURL(file));
    setImagePreviews(previews);
  };

  const removeImage = (index: number) => {
    const updatedFiles = images.filter((_, i) => i !== index);
    setImages(updatedFiles);
    setImagePreviews(updatedFiles.map((file) => URL.createObjectURL(file)));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    // REQ-02 Validation: Title 5-120 chars, Description 20-3000 chars
    if (title.length < 5 || title.length > 120) {
      setError("Title must be between 5 and 120 characters");
      return;
    }
    if (description.length < 20 || description.length > 3000) {
      setError("Description must be between 20 and 3000 characters");
      return;
    }
    if (!categoryId || !propertyId) {
      setError("Please select both category and property");
      return;
    }

    setLoading(true);

    try {
      const payload: Record<string, unknown> = {
        title,
        description,
        category_id: categoryId,
        property_id: propertyId,
        asset_id: assetId || null,
        priority,
      };

      if (desiredStart) payload.desired_visit_window_start = new Date(desiredStart).toISOString();
      if (desiredEnd) payload.desired_visit_window_end = new Date(desiredEnd).toISOString();

      const created = await apiRequest<{ id: string }>("/requests", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      // Upload attached images if any (COMM-05)
      for (const file of images) {
        const formData = new FormData();
        formData.append("file", file);
        const token = localStorage.getItem("token");
        const orgId = localStorage.getItem("org_id");

        await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1"}/files/upload/${created.id}?file_type=REQUEST_IMAGE`,
          {
            method: "POST",
            headers: {
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
              ...(orgId ? { "X-Organization-ID": orgId } : {}),
            },
            body: formData,
          }
        ).catch((err) => console.error("Image upload failed", err));
      }

      router.push("/customer");
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to submit request");
      }
    } finally {
      setLoading(false);
    }
  };

  const filteredAssets = assets.filter((a) => !propertyId || a.property_id === propertyId);

  return (
    <div className="min-h-screen bg-slate-50 py-8 px-4 sm:px-6 max-w-3xl mx-auto">
      <Link
        href="/customer"
        className="inline-flex items-center text-sm font-medium text-slate-500 hover:text-slate-800 mb-6"
      >
        <ArrowLeft className="w-4 h-4 mr-1" /> Back to My Requests
      </Link>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 sm:p-8">
        <h1 className="text-2xl font-bold text-slate-900 mb-2">New Maintenance Request</h1>
        <p className="text-sm text-slate-500 mb-6">
          Provide detailed information so our dispatch team can schedule a qualified technician.
        </p>

        {error && (
          <div className="mb-6 p-4 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700 flex items-start gap-2">
            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5 text-red-500" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Title with live character count */}
          <div>
            <div className="flex justify-between items-center mb-1">
              <label htmlFor="title" className="block text-sm font-medium text-slate-700">
                Request Title <span className="text-red-500">*</span>
              </label>
              <span className={`text-xs ${title.length < 5 || title.length > 120 ? "text-amber-600 font-medium" : "text-slate-400"}`}>
                {title.length}/120
              </span>
            </div>
            <input
              id="title"
              type="text"
              required
              minLength={5}
              maxLength={120}
              placeholder="e.g. Air Conditioner leaking water in Conference Room B"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {/* Category & Priority in 2 columns */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="category" className="block text-sm font-medium text-slate-700 mb-1">
                Service Category <span className="text-red-500">*</span>
              </label>
              <select
                id="category"
                required
                value={categoryId}
                onChange={(e) => setCategoryId(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} (~{c.standard_duration_minutes} min)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="priority" className="block text-sm font-medium text-slate-700 mb-1">
                Priority
              </label>
              <select
                id="priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as RequestPriority)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
              >
                <option value="LOW">LOW (48h resolution SLA)</option>
                <option value="NORMAL">NORMAL (24h resolution SLA)</option>
                <option value="HIGH">HIGH (8h urgent SLA)</option>
              </select>
            </div>
          </div>

          {/* Property & Asset */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="property" className="block text-sm font-medium text-slate-700 mb-1">
                Property / Facility <span className="text-red-500">*</span>
              </label>
              <select
                id="property"
                required
                value={propertyId}
                onChange={(e) => setPropertyId(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
              >
                {properties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.address})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="asset" className="block text-sm font-medium text-slate-700 mb-1">
                Specific Equipment / Asset <span className="text-slate-400 font-normal">(Optional)</span>
              </label>
              <select
                id="asset"
                value={assetId}
                onChange={(e) => setAssetId(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
              >
                <option value="">-- No specific asset --</option>
                {filteredAssets.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} [{a.code}]
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Desired Visit Window */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="startWindow" className="block text-sm font-medium text-slate-700 mb-1">
                Desired Visit Window Start <span className="text-slate-400 font-normal">(Optional)</span>
              </label>
              <input
                id="startWindow"
                type="datetime-local"
                value={desiredStart}
                onChange={(e) => setDesiredStart(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label htmlFor="endWindow" className="block text-sm font-medium text-slate-700 mb-1">
                Desired Visit Window End <span className="text-slate-400 font-normal">(Optional)</span>
              </label>
              <input
                id="endWindow"
                type="datetime-local"
                value={desiredEnd}
                onChange={(e) => setDesiredEnd(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </div>

          {/* Description with character counter (20-3000 chars) */}
          <div>
            <div className="flex justify-between items-center mb-1">
              <label htmlFor="description" className="block text-sm font-medium text-slate-700">
                Detailed Description <span className="text-red-500">*</span>
              </label>
              <span className={`text-xs ${description.length < 20 || description.length > 3000 ? "text-amber-600 font-medium" : "text-slate-400"}`}>
                {description.length}/3000 (min 20)
              </span>
            </div>
            <textarea
              id="description"
              required
              rows={4}
              minLength={20}
              maxLength={3000}
              placeholder="Describe the issue, symptoms, exact location inside the building, and any access instructions..."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {/* Image Uploads (up to 3 files) (REQ-01, COMM-05) */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Photographs / Evidence <span className="text-slate-400 font-normal">(Up to 3 images, JPEG/PNG/WebP, max 10MB)</span>
            </label>
            <div className="mt-1 flex items-center gap-4">
              {images.length < 3 && (
                <label className="cursor-pointer border-2 border-dashed border-slate-300 hover:border-indigo-500 rounded-lg px-4 py-3 flex items-center gap-2 text-sm text-slate-600 transition">
                  <Upload className="w-4 h-4 text-slate-400" />
                  <span>Choose Image</span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    className="hidden"
                    onChange={handleImageChange}
                  />
                </label>
              )}
            </div>

            {/* Previews */}
            {imagePreviews.length > 0 && (
              <div className="flex gap-3 mt-3">
                {imagePreviews.map((src, idx) => (
                  <div key={idx} className="relative w-20 h-20 rounded-lg overflow-hidden border border-slate-200">
                    <img src={src} alt="Preview" className="w-full h-full object-cover" />
                    <button
                      type="button"
                      onClick={() => removeImage(idx)}
                      className="absolute top-1 right-1 bg-red-600 text-white rounded-full p-0.5 hover:bg-red-700 transition"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Submit */}
          <div className="pt-4 border-t flex justify-end gap-3">
            <Link
              href="/customer"
              className="px-4 py-2 text-sm font-medium text-slate-600 hover:text-slate-900 border border-slate-300 rounded-lg"
            >
              Cancel
            </Link>
            <button
              type="submit"
              disabled={loading || fetching}
              className="px-6 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-medium text-sm rounded-lg flex items-center gap-2 disabled:opacity-50 transition"
            >
              {loading ? (
                <span>Submitting...</span>
              ) : (
                <>
                  <Send className="w-4 h-4" /> Submit Request
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

